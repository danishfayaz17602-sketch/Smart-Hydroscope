"""Transparent, unit-aware hydrology calculations."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RunoffResult:
    potential_retention_mm: float
    initial_abstraction_mm: float
    runoff_mm: float


def scs_curve_number_runoff(
    rainfall_mm: float,
    curve_number: float,
    initial_abstraction_ratio: float = 0.2,
) -> RunoffResult:
    """Return direct-runoff depth using the event SCS-CN equation.

    S = 25400/CN - 254 (mm)
    Ia = lambda * S
    Q = (P - Ia)^2 / (P - Ia + S), for P > Ia; otherwise 0.
    """
    if rainfall_mm < 0:
        raise ValueError("rainfall_mm must be non-negative")
    if not 0 < curve_number <= 100:
        raise ValueError("curve_number must be in the interval (0, 100]")
    if not 0 <= initial_abstraction_ratio <= 1:
        raise ValueError("initial_abstraction_ratio must be between 0 and 1")

    retention = 25400.0 / curve_number - 254.0
    abstraction = initial_abstraction_ratio * retention
    excess = rainfall_mm - abstraction

    if excess <= 0:
        runoff = 0.0
    else:
        denominator = excess + retention
        runoff = excess * excess / denominator if denominator > 0 else 0.0

    return RunoffResult(
        potential_retention_mm=retention,
        initial_abstraction_mm=abstraction,
        runoff_mm=runoff,
    )


def runoff_volume_m3(runoff_mm: float, area_km2: float) -> float:
    """Convert runoff depth (mm) over area (km²) into volume (m³)."""
    if runoff_mm < 0 or area_km2 <= 0:
        raise ValueError("runoff_mm must be non-negative and area_km2 must be positive")
    return runoff_mm * area_km2 * 1000.0
