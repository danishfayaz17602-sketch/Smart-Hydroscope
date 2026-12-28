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


def geodesic_catchment_measurements(payload: dict[str, Any]) -> dict[str, float | str]:
    """Measure Polygon/MultiPolygon area and perimeter on the WGS84 ellipsoid.

    Input coordinates are assumed to be longitude, latitude in EPSG:4326.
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

    polygons = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    area_m2 = 0.0
    perimeter_m = 0.0

    for polygon in polygons:
        # abs() handles either ring orientation; holes are included in net area.
        polygon_area, polygon_perimeter = _GEOD.geometry_area_perimeter(polygon)
        area_m2 += abs(polygon_area)
        perimeter_m += polygon_perimeter

    if area_m2 <= 0:
        raise GeoJSONError("Polygon area must be greater than zero")

    return {
        "geometry_type": geom.geom_type,
        "area_km2": area_m2 / 1_000_000.0,
        "area_hectares": area_m2 / 10_000.0,
        "perimeter_km": perimeter_m / 1000.0,
    }
