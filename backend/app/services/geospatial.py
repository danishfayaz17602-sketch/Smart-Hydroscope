"""Geodesic measurements for WGS84 GeoJSON catchment boundaries."""
from typing import Any

from pyproj import Geod
from shapely.geometry import shape
from shapely.validation import explain_validity

_GEOD = Geod(ellps="WGS84")


class GeoJSONError(ValueError):
    """Raised when a GeoJSON object cannot be measured safely."""


def _extract_geometry(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise GeoJSONError("GeoJSON input must be an object")
    if payload.get("type") == "Feature":
        geometry = payload.get("geometry")
        if not isinstance(geometry, dict):
            raise GeoJSONError("GeoJSON Feature must contain a geometry")
        return geometry
    return payload


def _ring_measurements(coordinates: Any) -> tuple[float, float]:
    """Return absolute geodesic ring area (m²) and perimeter (m)."""
    longitudes, latitudes = zip(*[(point[0], point[1]) for point in coordinates])
    area_m2, perimeter_m = _GEOD.polygon_area_perimeter(longitudes, latitudes)
    return abs(area_m2), perimeter_m


def geodesic_catchment_measurements(payload: dict[str, Any]) -> dict[str, float | str]:
    """Measure Polygon/MultiPolygon area and perimeter on the WGS84 ellipsoid.

    Input coordinates are assumed to be longitude, latitude in EPSG:4326.
    Interior rings are subtracted from area and included in perimeter.
    """
    geometry_json = _extract_geometry(payload)
    try:
        geom = shape(geometry_json)
    except Exception as exc:
        raise GeoJSONError(f"Could not parse GeoJSON geometry: {exc}") from exc

    if geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise GeoJSONError("Only GeoJSON Polygon and MultiPolygon geometries are supported")
    if geom.is_empty:
        raise GeoJSONError("Geometry must not be empty")
    if not geom.is_valid:
        raise GeoJSONError(f"Invalid polygon: {explain_validity(geom)}")

    min_lon, min_lat, max_lon, max_lat = geom.bounds
    if min_lon < -180 or max_lon > 180 or min_lat < -90 or max_lat > 90:
        raise GeoJSONError("Coordinates must be WGS84 longitude/latitude (EPSG:4326)")

    polygons = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    net_area_m2 = 0.0
    perimeter_m = 0.0

    for polygon in polygons:
        exterior_area, exterior_perimeter = _ring_measurements(polygon.exterior.coords)
        net_area_m2 += exterior_area
        perimeter_m += exterior_perimeter

        for interior in polygon.interiors:
            hole_area, hole_perimeter = _ring_measurements(interior.coords)
            net_area_m2 -= hole_area
            perimeter_m += hole_perimeter

    if net_area_m2 <= 0:
        raise GeoJSONError("Net polygon area must be greater than zero")

    return {
        "geometry_type": geom.geom_type,
        "area_km2": net_area_m2 / 1_000_000.0,
        "area_hectares": net_area_m2 / 10_000.0,
        "perimeter_km": perimeter_m / 1000.0,
    }
