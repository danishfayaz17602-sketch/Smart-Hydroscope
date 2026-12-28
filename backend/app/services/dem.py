"""DEM conditioning, D8 flow routing, accumulation and watershed delineation."""
from __future__ import annotations

from collections import deque
import heapq
import math
from typing import Any

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.features import shapes
from app.services.hydraulics import depth_map
from rasterio.io import MemoryFile
from rasterio.warp import transform_geom
from shapely.geometry import shape, mapping
from shapely.ops import unary_union


MAX_DEM_BYTES = 50 * 1024 * 1024
MAX_DEM_CELLS = 500_000
D8_NEIGHBOURS = (
    (-1, -1, 2 ** 7), (-1, 0, 2 ** 6), (-1, 1, 2 ** 5),
    (0, -1, 2 ** 0),                 (0, 1, 2 ** 4),
    (1, -1, 2 ** 1),  (1, 0, 2 ** 2),  (1, 1, 2 ** 3),
)


class DEMError(ValueError):
    """Raised when a DEM cannot safely support watershed analysis."""


def _fill_depressions(elevation: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Priority-Flood depression filling with a tiny drainage gradient on flats."""
    height, width = elevation.shape
    filled = elevation.astype(np.float64, copy=True)
    visited = np.zeros(valid.shape, dtype=bool)
    queue: list[tuple[float, int]] = []
    epsilon = 0.001

    for row in range(height):
        for col in range(width):
            if not valid[row, col]:
                continue
            is_boundary = row in (0, height - 1) or col in (0, width - 1)
            if not is_boundary:
                is_boundary = any(
                    not valid[row + dr, col + dc]
                    for dr, dc, _ in D8_NEIGHBOURS
                    if 0 <= row + dr < height and 0 <= col + dc < width
                )
            if is_boundary:
                visited[row, col] = True
                index = row * width + col
                heapq.heappush(queue, (float(filled[row, col]), index))

    while queue:
        level, index = heapq.heappop(queue)
        row, col = divmod(index, width)
        for dr, dc, _ in D8_NEIGHBOURS:
            nr, nc = row + dr, col + dc
            if not (0 <= nr < height and 0 <= nc < width) or not valid[nr, nc]:
                continue
            if visited[nr, nc]:
                continue
            visited[nr, nc] = True
            original = float(elevation[nr, nc])
            filled_level = max(original, level + epsilon) if original <= level else original
            filled[nr, nc] = filled_level
            heapq.heappush(queue, (filled_level, nr * width + nc))

    return filled


def _flow_graph(elevation: np.ndarray, valid: np.ndarray, transform: Any) -> np.ndarray:
    """Return a flattened downstream-cell index for each valid cell (-1 at outlets)."""
    height, width = elevation.shape
    flow_to = np.full(height * width, -1, dtype=np.int64)
    x_size = math.hypot(transform.a, transform.d)
    y_size = math.hypot(transform.b, transform.e)
    diagonal = math.hypot(x_size, y_size)

    for row in range(height):
        for col in range(width):
            if not valid[row, col]:
                continue
            current = float(elevation[row, col])
            best_slope = 0.0
            best_index = -1
            for dr, dc, _ in D8_NEIGHBOURS:
                nr, nc = row + dr, col + dc
                if not (0 <= nr < height and 0 <= nc < width) or not valid[nr, nc]:
                    continue
                distance = diagonal if dr and dc else (y_size if dr else x_size)
                slope = (current - float(elevation[nr, nc])) / distance
                if slope > best_slope:
                    best_slope = slope
                    best_index = nr * width + nc
            flow_to[row * width + col] = best_index

    return flow_to


def _accumulate(flow_to: np.ndarray, valid_flat: np.ndarray) -> np.ndarray:
    """Accumulate contributing cell counts using a topological queue."""
    size = flow_to.size
    downstream = flow_to[valid_flat]
    downstream = downstream[downstream >= 0]
    indegree = np.bincount(downstream, minlength=size).astype(np.int64)
    accumulation = np.zeros(size, dtype=np.float64)
    accumulation[valid_flat] = 1.0
    queue = deque(np.flatnonzero(valid_flat & (indegree == 0)).tolist())

    while queue:
        index = queue.popleft()
        target = int(flow_to[index])
        if target >= 0:
            accumulation[target] += accumulation[index]
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)

    return accumulation


def _upstream_mask(flow_to: np.ndarray, valid_flat: np.ndarray, outlet: int) -> np.ndarray:
    """Trace all cells draining to the selected outlet using compact adjacency arrays."""
    size = flow_to.size
    targets = flow_to[valid_flat]
    targets = targets[targets >= 0]
    counts = np.bincount(targets, minlength=size)
    offsets = np.empty(size + 1, dtype=np.int64)
    offsets[0] = 0
    np.cumsum(counts, out=offsets[1:])
    upstream = np.empty(int(offsets[-1]), dtype=np.int64)
    cursor = offsets[:-1].copy()

    for index in np.flatnonzero(valid_flat):
        target = int(flow_to[index])
        if target >= 0:
            position = cursor[target]
            upstream[position] = index
            cursor[target] += 1

    basin = np.zeros(size, dtype=bool)
    basin[outlet] = True
    queue = deque([outlet])
    while queue:
        target = queue.popleft()
        for position in range(offsets[target], offsets[target + 1]):
            source = int(upstream[position])
            if not basin[source]:
                basin[source] = True
                queue.append(source)
    return basin


def analyse_dem_watershed(
    dem_bytes: bytes,
    outlet_longitude: float,
    outlet_latitude: float,
    snap_distance_cells: int = 3,
    surface: dict | None = None,
) -> dict[str, Any]:
    """Delineate a raster DEM watershed at a WGS84 pour point using D8 routing."""
    if not dem_bytes:
        raise DEMError("DEM upload is empty")
    if len(dem_bytes) > MAX_DEM_BYTES:
        raise DEMError("DEM file must be 50 MB or smaller")
    if not (-180 <= outlet_longitude <= 180 and -90 <= outlet_latitude <= 90):
        raise DEMError("Pour point must be valid WGS84 longitude and latitude")
    if not 0 <= snap_distance_cells <= 10:
        raise DEMError("snap_distance_cells must be between 0 and 10")

    try:
        with MemoryFile(dem_bytes) as memory_file:
            with memory_file.open() as dataset:
                if dataset.count < 1:
                    raise DEMError("DEM must contain at least one elevation band")
                if dataset.crs is None:
                    raise DEMError("DEM must define its coordinate reference system (CRS)")
                source_crs = CRS.from_user_input(dataset.crs)
                if not source_crs.is_projected:
                    raise DEMError("DEM must use a projected CRS with linear units in metres")
                unit_factor = source_crs.axis_info[0].unit_conversion_factor
                if not math.isclose(unit_factor, 1.0, rel_tol=0, abs_tol=1e-9):
                    raise DEMError("DEM projected CRS must use metres as its horizontal unit")
                height, width = dataset.height, dataset.width
                if height * width > MAX_DEM_CELLS:
                    raise DEMError(f"DEM exceeds the {MAX_DEM_CELLS:,}-cell processing limit")
                if height < 3 or width < 3:
                    raise DEMError("DEM must be at least 3 by 3 cells")

                if surface and height * width > 10_000:
                    raise DEMError("Depth mapping supports at most 10,000 DEM cells")
                masked = dataset.read(1, masked=True).astype(np.float64)
                elevation = np.asarray(masked.filled(np.nan), dtype=np.float64)
                valid = np.isfinite(elevation) & ~np.ma.getmaskarray(masked)
                valid_count = int(valid.sum())
                if valid_count < 9:
                    raise DEMError("DEM contains too few valid elevation cells")

                transformer = Transformer.from_crs("EPSG:4326", source_crs, always_xy=True)
                x, y = transformer.transform(outlet_longitude, outlet_latitude)
                row, col = dataset.index(x, y)
                if not (0 <= row < height and 0 <= col < width):
                    raise DEMError("Pour point is outside the uploaded DEM extent")

                filled = _fill_depressions(elevation, valid)
                flow_to = _flow_graph(filled, valid, dataset.transform)
                valid_flat = valid.ravel()
                accumulation = _accumulate(flow_to, valid_flat)

                radius = snap_distance_cells
                row_start, row_end = max(0, row - radius), min(height, row + radius + 1)
                col_start, col_end = max(0, col - radius), min(width, col + radius + 1)
                candidates = [
                    r * width + c
                    for r in range(row_start, row_end)
                    for c in range(col_start, col_end)
                    if valid[r, c] and accumulation[r * width + c] > 0
                ]
                if not candidates:
                    raise DEMError("No valid DEM cells were found near the pour point")
                outlet = max(candidates, key=lambda index: accumulation[index])
                basin_flat = _upstream_mask(flow_to, valid_flat, outlet)
                basin = basin_flat.reshape((height, width))
                if not basin.any():
                    raise DEMError("No upstream cells drain to the selected pour point")

                pixel_area_m2 = abs(
                    dataset.transform.a * dataset.transform.e
                    - dataset.transform.b * dataset.transform.d
                )
                if pixel_area_m2 <= 0:
                    raise DEMError("DEM has an invalid pixel transform")
                area_km2 = float(basin.sum() * pixel_area_m2 / 1_000_000)
                cell_area_km2 = pixel_area_m2 / 1_000_000

                geometries = [
                    shape(geometry)
                    for geometry, value in shapes(
                        basin.astype(np.uint8),
                        mask=basin,
                        transform=dataset.transform,
                    )
                    if value == 1
                ]
                basin_geometry = unary_union(geometries).simplify(
                    tolerance=math.sqrt(pixel_area_m2) * 0.5,
                    preserve_topology=True,
                )
                geojson_geometry = transform_geom(
                    dataset.crs,
                    "EPSG:4326",
                    mapping(basin_geometry),
                    precision=7,
                )
                outlet_row, outlet_col = divmod(outlet, width)
                outlet_x, outlet_y = dataset.xy(outlet_row, outlet_col)
                to_wgs84 = Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True)
                snapped_lon, snapped_lat = to_wgs84.transform(outlet_x, outlet_y)
                snapped_distance = math.hypot(outlet_row - row, outlet_col - col)

                # A screening drainage network, bounded for browser display.
                threshold = max(5, math.ceil(0.03 * int(basin.sum())))
                nodes = np.flatnonzero(basin_flat & (accumulation >= threshold))
                nodes = nodes[nodes != outlet]
                targets = flow_to[nodes]
                lengths = np.hypot(
                    ((targets % width) - (nodes % width)) * dataset.transform.a
                    + ((targets // width) - (nodes // width)) * dataset.transform.b,
                    ((targets % width) - (nodes % width)) * dataset.transform.d
                    + ((targets // width) - (nodes // width)) * dataset.transform.e,
                )
                extra = {
                    "stream_threshold_cells": threshold,
                    "drainage_density_km_per_km2": float(lengths.sum() / 1000 / area_km2),
                    "stream_segments": int(nodes.size),
                }
                if 0 < nodes.size <= 2000:
                    ids = np.column_stack([nodes, targets]).ravel()
                    xs, ys = dataset.xy(ids // width, ids % width)
                    lon, lat = to_wgs84.transform(xs, ys)
                    extra["streams"] = {
                        "type": "MultiLineString",
                        "coordinates": np.column_stack([lon, lat]).reshape(-1, 2, 2).round(7).tolist(),
                    }
                if surface:
                    extra["surface"] = depth_map(
                        dataset, elevation, basin, (outlet_row, outlet_col), **surface
                    )
                return {
                    **extra,
                    "geometry": geojson_geometry,
                    "area_km2": round(area_km2, 6),
                    "area_hectares": round(area_km2 * 100, 4),
                    "valid_dem_cells": valid_count,
                    "watershed_cells": int(basin.sum()),
                    "cell_area_m2": round(pixel_area_m2, 4),
                    "outlet_flow_accumulation_cells": int(accumulation[outlet]),
                    "outlet_contributing_area_km2": round(
                        float(accumulation[outlet] * cell_area_km2), 6
                    ),
                    "requested_outlet": {
                        "longitude": outlet_longitude,
                        "latitude": outlet_latitude,
                    },
                    "snapped_outlet": {
                        "longitude": float(snapped_lon),
                        "latitude": float(snapped_lat),
                        "row": int(outlet_row),
                        "column": int(outlet_col),
                    },
                    "snap_distance_cells": round(snapped_distance, 3),
                    "method": "Priority-Flood depression filling + D8 flow direction and accumulation",
                    "assumptions": [
                        "Input DEM is a single-band elevation raster in a projected metre-based CRS.",
                        "D8 routes each cell to its steepest downslope neighbour.",
                        "Priority-Flood fills enclosed depressions and applies a 1 mm gradient across filled flats.",
                        "The pour point is snapped to the cell with maximum flow accumulation in the configured search window.",
                        "Watershed area is the count of contributing raster cells multiplied by projected cell area.",
                        "The result depends on DEM resolution, vertical quality, nodata boundaries, and outlet placement; validate against authoritative hydrography before engineering use.",
                    ],
                }
    except DEMError:
        raise
    except (rasterio.errors.RasterioError, ValueError, OSError, OverflowError) as exc:
        raise DEMError(f"Unable to read or process DEM: {exc}") from exc



def create_demo_dem() -> tuple[bytes, float, float]:
    """Create a small synthetic projected DEM and a pour point at its lower valley outlet."""
    from rasterio.transform import from_origin
    from rasterio.io import MemoryFile

    height = width = 61
    rows, cols = np.mgrid[0:height, 0:width]
    centre_col = width // 2
    # Two tributaries meet a sinuous valley. Low ridges separate sub-basins.
    centre = centre_col + 5 * np.sin(rows * np.pi / 30)
    trunk = np.abs(cols - centre)
    west = np.abs(cols - (centre - np.maximum(0, 37 - rows) * 0.60))
    east = np.abs(cols - (centre + np.maximum(0, 44 - rows) * 0.53))
    relief = np.minimum(trunk, np.minimum(west, east) + 0.14 * trunk)
    elevation = (
        1800 - rows * 0.45 + 0.50 * relief ** 1.16
        + 0.32 * np.sin(cols * 0.6) * np.cos(rows * 0.3)
        + 0.25 * np.maximum(0, trunk - 15) ** 1.5
    ).astype("float32")
    transform = from_origin(480_000, 3_775_000, 30, 30)
    crs = "EPSG:32643"
    with MemoryFile() as memory_file:
        with memory_file.open(
            driver="GTiff",
            height=height,
            width=width,
            count=1,
            dtype="float32",
            crs=crs,
            transform=transform,
            nodata=-9999,
        ) as dataset:
            dataset.write(elevation, 1)
        dem_bytes = memory_file.read()

    outlet_x, outlet_y = rasterio.transform.xy(transform, height - 1, centre_col)
    to_wgs84 = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    longitude, latitude = to_wgs84.transform(outlet_x, outlet_y)
    return dem_bytes, float(longitude), float(latitude)
