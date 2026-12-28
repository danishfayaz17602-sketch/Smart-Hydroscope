"""Event hydrograph generation and rainfall sensitivity scenarios.

Uses cumulative SCS-CN excess rainfall and a tabulated NRCS/SCS dimensionless
unit hydrograph. It is a lumped event model, not a hydraulic flood model.
"""
from __future__ import annotations

from datetime import datetime
import math
from typing import Any

from app.services.hydrology import scs_curve_number_runoff


# Standard tabulated NRCS dimensionless unit-hydrograph coordinates.
_T_UH = (0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1, 1.1, 1.2, 1.3,
         1.4, 1.5, 1.6, 1.8, 2, 2.2, 2.4, 2.6, 2.8, 3, 3.5, 4, 4.5, 5)
_Q_UH = (0, .03, .10, .19, .31, .47, .66, .82, .93, .99, 1, .99, .93,
         .86, .78, .68, .56, .39, .28, .20, .15, .11, .08, .06, .03, .015, .008, 0)


class HydrographError(ValueError):
    """Raised when an event hyetograph cannot be modelled safely."""


def _interpolate_unit_hydrograph(ratio: float) -> float:
    if ratio <= 0 or ratio >= 5:
        return 0.0
    for index in range(1, len(_T_UH)):
        if ratio <= _T_UH[index]:
            left_t, right_t = _T_UH[index - 1], _T_UH[index]
            left_q, right_q = _Q_UH[index - 1], _Q_UH[index]
            fraction = (ratio - left_t) / (right_t - left_t)
            return left_q + fraction * (right_q - left_q)
    return 0.0


def _timestamp(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise HydrographError("All rainfall timestamps must include a timezone")
    return parsed


def generate_event_hydrograph(
    rainfall_series: list[dict[str, Any]],
    area_km2: float,
    curve_number: float,
    time_of_concentration_hr: float,
    initial_abstraction_ratio: float = 0.2,
) -> dict[str, Any]:
    """Transform interval rainfall depths into a direct-runoff hydrograph."""
    if not 0 < area_km2 <= 1_000_000:
        raise HydrographError("area_km2 must be greater than 0 and at most 1,000,000")
    if not 0 < curve_number <= 100:
        raise HydrographError("curve_number must be in (0, 100]")
    if not 0.01 <= time_of_concentration_hr <= 720:
        raise HydrographError("time_of_concentration_hr must be between 0.01 and 720")
    if not 0 <= initial_abstraction_ratio <= 1:
        raise HydrographError("initial_abstraction_ratio must be between 0 and 1")
    if not 2 <= len(rainfall_series) <= 500:
        raise HydrographError("rainfall_series must contain between 2 and 500 intervals")

    try:
        observations = [
            (_timestamp(item["timestamp"]), float(item["rainfall_mm"]))
            for item in rainfall_series
        ]
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, HydrographError):
            raise
        raise HydrographError("Each rainfall interval needs a timestamp and numeric rainfall_mm") from exc

    observations.sort(key=lambda item: item[0])
    if any(not math.isfinite(depth) or depth < 0 for _, depth in observations):
        raise HydrographError("Rainfall depths must be finite and non-negative")
    if len({stamp for stamp, _ in observations}) != len(observations):
        raise HydrographError("Rainfall timestamps must be unique")

    deltas = [
        (observations[i][0] - observations[i - 1][0]).total_seconds() / 3600
        for i in range(1, len(observations))
    ]
    interval_hr = deltas[0]
    if interval_hr <= 0 or any(
        not math.isclose(delta, interval_hr, rel_tol=0.01, abs_tol=1e-6)
        for delta in deltas
    ):
        raise HydrographError("Rainfall intervals must be regularly spaced; resolve missing or irregular timestamps")

    depths = [depth for _, depth in observations]
    cumulative_rain = 0.0
    previous_excess = 0.0
    excess_depths: list[float] = []
    for depth in depths:
        cumulative_rain += depth
        cumulative_runoff = scs_curve_number_runoff(
            cumulative_rain, curve_number, initial_abstraction_ratio
        ).runoff_mm
        incremental_excess = max(0.0, cumulative_runoff - previous_excess)
        excess_depths.append(incremental_excess)
        previous_excess = cumulative_runoff

    total_excess = sum(excess_depths)
    lag_hr = 0.6 * time_of_concentration_hr
    time_to_peak_hr = interval_hr / 2 + lag_hr
    peak_per_mm = 0.208 * area_km2 / time_to_peak_hr
    dt_hr = min(interval_hr / 2, time_to_peak_hr / 20)
    dt_hr = max(dt_hr, time_to_peak_hr / 1000)
    end_hr = (len(depths) * interval_hr) + 5 * time_to_peak_hr
    count = min(5000, int(math.ceil(end_hr / dt_hr)) + 1)
    dt_hr = end_hr / max(1, count - 1)
    discharge = [0.0] * count

    for interval_index, excess_mm in enumerate(excess_depths):
        if excess_mm <= 0:
            continue
        pulse_time = (interval_index + 1) * interval_hr
        for sample_index in range(count):
            elapsed = sample_index * dt_hr - pulse_time
            if elapsed < 0:
                continue
            ratio = elapsed / time_to_peak_hr
            if ratio >= 5:
                break
            discharge[sample_index] += excess_mm * peak_per_mm * _interpolate_unit_hydrograph(ratio)

    peak_index = max(range(count), key=discharge.__getitem__)
    peak_discharge = discharge[peak_index]
    hydrograph_volume = sum(
        (discharge[i] + discharge[i + 1]) * 0.5 * dt_hr * 3600
        for i in range(count - 1)
    )
    theoretical_volume = total_excess * area_km2 * 1000
    return {
        "method": "Cumulative SCS-CN excess rainfall + NRCS dimensionless unit hydrograph",
        "area_km2": area_km2,
        "curve_number": curve_number,
        "time_of_concentration_hr": time_of_concentration_hr,
        "lag_time_hr": lag_hr,
        "rainfall_interval_hr": interval_hr,
        "time_to_peak_hr": time_to_peak_hr,
        "total_rainfall_mm": sum(depths),
        "effective_rainfall_mm": total_excess,
        "runoff_volume_m3": theoretical_volume,
        "hydrograph_integrated_volume_m3": hydrograph_volume,
        "peak_discharge_m3s": peak_discharge,
        "time_to_peak_from_start_hr": peak_index * dt_hr,
        "time_step_minutes": dt_hr * 60,
        "series": [
            {"time_hr": round(index * dt_hr, 5), "discharge_m3s": round(value, 6)}
            for index, value in enumerate(discharge)
        ],
        "assumptions": [
            "Rainfall values are interval-accumulated depths in millimetres at regular, timezone-aware timestamps.",
            "Cumulative SCS-CN runoff is differenced to estimate incremental effective rainfall.",
            "Catchment response is lumped and spatially uniform; the supplied Curve Number represents the whole catchment.",
            "Lag time is assumed to be 0.6 times the user-supplied time of concentration.",
            "The tabulated NRCS dimensionless unit hydrograph is scaled using the standard 0.208 SI peak factor.",
            "Baseflow, channel routing, infiltration recovery, spatial rainfall variation, and hydraulic backwater are not represented.",
            "This event hydrograph is an estimate for screening and learning, not a calibrated flood forecast or design discharge.",
        ],
    }


def compare_rainfall_scenarios(
    rainfall_series: list[dict[str, Any]],
    area_km2: float,
    curve_number: float,
    time_of_concentration_hr: float,
    multipliers: list[float] | None = None,
    initial_abstraction_ratio: float = 0.2,
) -> dict[str, Any]:
    """Compare deterministic rainfall-depth multipliers using the same model."""
    factors = multipliers or [0.75, 1.0, 1.25, 1.5, 2.0]
    if not 2 <= len(factors) <= 10:
        raise HydrographError("Provide between 2 and 10 rainfall scenario multipliers")
    if any(not math.isfinite(factor) or not 0.1 <= factor <= 5 for factor in factors):
        raise HydrographError("Scenario multipliers must be between 0.1 and 5")
    if len(set(factors)) != len(factors):
        raise HydrographError("Scenario multipliers must be unique")

    scenarios = []
    for factor in factors:
        scaled = [
            {"timestamp": item["timestamp"], "rainfall_mm": float(item["rainfall_mm"]) * factor}
            for item in rainfall_series
        ]
        result = generate_event_hydrograph(
            scaled, area_km2, curve_number, time_of_concentration_hr,
            initial_abstraction_ratio,
        )
        scenarios.append({
            "label": f"{factor:g}x rainfall",
            "rainfall_multiplier": factor,
            "total_rainfall_mm": result["total_rainfall_mm"],
            "effective_rainfall_mm": result["effective_rainfall_mm"],
            "runoff_volume_m3": result["runoff_volume_m3"],
            "peak_discharge_m3s": result["peak_discharge_m3s"],
            "time_to_peak_hr": result["time_to_peak_from_start_hr"],
        })
    return {
        "method": "Deterministic rainfall-depth sensitivity; same SCS-CN and NRCS unit hydrograph parameters",
        "scenarios": scenarios,
        "warning": "These are rainfall sensitivity cases, not return-period storms, flood extents, or official warnings.",
    }
