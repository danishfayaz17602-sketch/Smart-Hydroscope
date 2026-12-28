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


class RainfallInterval(BaseModel):
    timestamp: str
    rainfall_mm: float = Field(ge=0, le=2000)

    @field_validator("rainfall_mm")
    @classmethod
    def rainfall_is_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("rainfall_mm must be finite")
        return value


class HydrographRequest(BaseModel):
    rainfall_series: list[RainfallInterval] = Field(min_length=2, max_length=500)
    area_km2: float = Field(gt=0, le=1_000_000)
    curve_number: float = Field(gt=0, le=100)
    time_of_concentration_hr: float = Field(ge=0.01, le=720)
    initial_abstraction_ratio: float = Field(default=0.2, ge=0, le=1)


class ScenarioRequest(HydrographRequest):
    rainfall_multipliers: list[float] = Field(default_factory=lambda: [0.75, 1.0, 1.25, 1.5, 2.0], min_length=2, max_length=10)

    @field_validator("rainfall_multipliers")
    @classmethod
    def validate_multipliers(cls, values: list[float]) -> list[float]:
        if any(not math.isfinite(value) or not 0.1 <= value <= 5 for value in values):
            raise ValueError("Rainfall multipliers must be finite and between 0.1 and 5")
        if len(set(values)) != len(values):
            raise ValueError("Rainfall multipliers must be unique")
        return values


class AnalysisSaveRequest(BaseModel):
    analysis_type: Literal["rainfall", "runoff", "catchment", "watershed", "hydrograph", "scenario", "combined"]
    payload: dict[str, Any]
