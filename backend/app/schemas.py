"""Validated API request and response schemas."""
import math
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class SCSCNRequest(BaseModel):
    """Single-event runoff estimate using the SCS Curve Number method."""

    rainfall_mm: float = Field(ge=0, le=2000, description="Event rainfall depth in mm")
    curve_number: float = Field(gt=0, le=100, description="Dimensionless SCS curve number")
    area_km2: float | None = Field(default=None, gt=0, le=1_000_000, description="Catchment area in km²")
    initial_abstraction_ratio: float = Field(
        default=0.2, ge=0, le=1,
        description="Ia/S ratio; default 0.2 is the conventional assumption"
    )

    @field_validator("rainfall_mm", "curve_number", "area_km2", "initial_abstraction_ratio")
    @classmethod
    def finite_values(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("Value must be finite")
        return value


class SCSCNResponse(BaseModel):
    method: Literal["SCS Curve Number"]
    rainfall_mm: float
    curve_number: float
    potential_retention_mm: float
    initial_abstraction_mm: float
    runoff_mm: float
    runoff_fraction: float
    area_km2: float | None
    runoff_volume_m3: float | None
    assumptions: list[str]


class CatchmentAreaRequest(BaseModel):
    """GeoJSON Polygon or MultiPolygon geometry / Feature."""
    geojson: dict[str, Any]


class CatchmentAreaResponse(BaseModel):
    geometry_type: Literal["Polygon", "MultiPolygon"]
    area_km2: float
    area_hectares: float
    perimeter_km: float
    measurement: str
    crs_assumption: str
