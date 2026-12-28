"""Rectangular channel capacity and bounded two-dimensional rain-on-grid screening."""
import base64
import math

import numpy as np
from rasterio.io import MemoryFile


def channel_capacity(width_m, depth_m, slope, roughness, peak_m3s):
    area = width_m * depth_m
    radius = area / (width_m + 2 * depth_m)
    velocity = radius ** (2 / 3) * math.sqrt(slope) / roughness
    capacity = area * velocity
    return {
        "capacity_m3s": capacity, "velocity_ms": velocity, "margin_m3s": capacity - peak_m3s,
        "warning": "Bankfull uniform flow only. No freeboard, bends, obstructions or backwater.",
    }


def route_grid(bed, basin, outlet, dx, dy, excess_mm, minutes, roughness):
    """Explicit conservative transfers across four faces, with one free-draining sink."""
    active = basin.copy()
    active[outlet] = False
    if not active.any():
        raise ValueError("Depth mapping requires at least two contributing cells")
    # Orient each face once and use the sign of its water-level difference.
    cells = np.arange(bed.size).reshape(bed.shape)
    first, second, distances = [], [], []
    for axis, size in [(0, dy), (1, dx)]:
        a = cells.take(range(cells.shape[axis] - 1), axis=axis)
        b = cells.take(range(1, cells.shape[axis]), axis=axis)
        mask = basin.flat[a] & basin.flat[b]
        first.append(a[mask])
        second.append(b[mask])
        distances.append(np.full(mask.sum(), size))
    left, right, spacing = map(np.concatenate, (first, second, distances))
    bed_flat = bed.ravel()
    crest = np.maximum(bed_flat[left], bed_flat[right])
    depth = np.zeros(bed.size)
    peak = depth.copy()
    sink = np.ravel_multi_index(outlet, bed.shape)
    rain_seconds = minutes * 60
    steps = math.ceil(rain_seconds / 5)
    dt = rain_seconds / steps
    rain = basin.ravel() * (excess_mm / 1000 / steps)
    drained = 0.0
    limited_steps = 0
    for index in range(steps * 2):
        if index < steps:
            depth += rain
        drained += depth[sink]
        depth[sink] = 0
        head = bed_flat + depth
        delta = head[left] - head[right]
        source = np.where(delta >= 0, left, right)
        target = np.where(delta >= 0, right, left)
        wet = np.maximum(head[source] - crest, 0)
        flow = dt * wet ** (5 / 3) * np.sqrt(np.abs(delta) / spacing) / (roughness * spacing)
        # Limit transfers before two levels cross and conserve the donor's water.
        cap = np.minimum(np.abs(delta) / 8, depth[source] / 4)
        limited_steps += int(np.any(flow > cap + 1e-12))
        transfer = np.minimum(flow, cap)
        depth -= np.bincount(source, transfer, minlength=depth.size)
        depth += np.bincount(target, transfer, minlength=depth.size)
        drained += depth[sink]
        depth[sink] = 0
        peak = np.maximum(peak, depth)
    volume_in = float(basin.sum()) * dx * dy * excess_mm / 1000
    stored = float(depth.sum() * dx * dy)
    out = float(drained * dx * dy)
    return peak.reshape(bed.shape), {
        "input_m3": volume_in, "stored_m3": stored, "drained_m3": out,
        "balance_error_m3": volume_in - stored - out,
        "limited_steps": limited_steps, "steps": steps * 2,
    }


def depth_map(dataset, bed, basin, outlet, excess_mm, minutes, roughness):
    transform = dataset.transform
    dx, dy = transform.a, -transform.e
    if bed.size > 10_000 or transform.b or transform.d or not (1 <= dx <= 500 and 1 <= dy <= 500):
        raise ValueError("Use a north-up DEM of at most 10,000 cells with 1–500 m spacing for depth mapping")
    if np.max(np.abs(bed[basin])) > 12000:
        raise ValueError("Check elevation units and DEM nodata values")
    peak, balance = route_grid(bed, basin, outlet, dx, dy, excess_mm, minutes, roughness)
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", width=dataset.width, height=dataset.height,
                         count=1, dtype="float32", crs=dataset.crs, transform=transform,
                         nodata=-9999, compress="deflate") as output:
            output.write(np.where(basin, peak, -9999).astype("float32"), 1)
            output.update_tags(units="m", description="Experimental simulated maximum depth")
        raster = base64.b64encode(memory.read()).decode("ascii")
    return {
        "method": "2D Manning diffusion-wave screening with flux limiters",
        "excess_mm": excess_mm, "minutes": minutes, "roughness": roughness,
        "maximum_depth_m": float(peak.max()), "area_above_5cm_m2": float((peak >= 0.05).sum() * dx * dy),
        "balance": balance, "geotiff_base64": raster,
        "peak_mm": np.where(basin, np.rint(peak * 1000), -1).astype(int).tolist(),
        "cell_width_m": dx, "cell_height_m": dy,
        "warning": "Illustrative surface ponding. Closed basin edges and a single drain. No inundation forecast.",
    }
