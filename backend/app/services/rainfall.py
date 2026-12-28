"""Rainfall CSV ingestion and quality-control summaries."""
from __future__ import annotations

import csv
import io
import math
import statistics
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any


MAX_ROWS = 10_000
REQUIRED_COLUMNS = {"timestamp", "rainfall_mm"}


class RainfallCSVError(ValueError):
    """Raised when rainfall CSV data cannot be safely interpreted."""


@dataclass(frozen=True)
class RainfallPoint:
    timestamp: str
    rainfall_mm: float


def _parse_timestamp(value: str, row_number: int) -> datetime:
    try:
        normalized = value.strip().replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)
    except (TypeError, ValueError) as exc:
        raise RainfallCSVError(
            f"Row {row_number}: timestamp must be ISO 8601, for example 2026-06-01T00:00:00Z"
        ) from exc


def analyse_rainfall_csv(raw_csv: str) -> dict[str, Any]:
    """Parse interval rainfall (mm) and return quality checks and daily totals.

    Required headers are timestamp and rainfall_mm. Each rainfall value must
    represent precipitation accumulated over that observation interval, not
    an instantaneous intensity. Rows with blank rainfall values are counted
    as missing and excluded from statistics.
    """
    if not raw_csv.strip():
        raise RainfallCSVError("CSV file is empty")

    reader = csv.DictReader(io.StringIO(raw_csv))
    if not reader.fieldnames:
        raise RainfallCSVError("CSV header row is missing")

    normalized_headers = {name.strip().lower(): name for name in reader.fieldnames if name}
    missing_columns = REQUIRED_COLUMNS - set(normalized_headers)
    if missing_columns:
        raise RainfallCSVError(
            "CSV must contain columns: timestamp and rainfall_mm"
        )

    points: list[tuple[datetime, float]] = []
    missing_rainfall_rows = 0
    parsed_rows = 0

    for row_number, row in enumerate(reader, start=2):
        parsed_rows += 1
        if parsed_rows > MAX_ROWS:
            raise RainfallCSVError(f"CSV exceeds the {MAX_ROWS:,}-row limit")

        timestamp_text = row.get(normalized_headers["timestamp"], "")
        rainfall_text = row.get(normalized_headers["rainfall_mm"], "")
        timestamp = _parse_timestamp(timestamp_text or "", row_number)

        if rainfall_text is None or not rainfall_text.strip():
            missing_rainfall_rows += 1
            continue

        try:
            rainfall = float(rainfall_text)
        except (TypeError, ValueError) as exc:
            raise RainfallCSVError(
                f"Row {row_number}: rainfall_mm must be a number or blank"
            ) from exc

        if not math.isfinite(rainfall) or rainfall < 0:
            raise RainfallCSVError(
                f"Row {row_number}: rainfall_mm must be a finite, non-negative value"
            )
        points.append((timestamp, rainfall))

    if not points:
        raise RainfallCSVError("No valid rainfall observations were found")

    points.sort(key=lambda item: item[0])
    timestamp_counts = Counter(timestamp for timestamp, _ in points)
    duplicate_timestamps = sorted(
        timestamp.isoformat() for timestamp, count in timestamp_counts.items() if count > 1
    )
    if duplicate_timestamps:
        preview = ", ".join(duplicate_timestamps[:3])
        suffix = "…" if len(duplicate_timestamps) > 3 else ""
        raise RainfallCSVError(
            f"Duplicate timestamps found ({len(duplicate_timestamps)}): {preview}{suffix}. "
            "Resolve duplicates before analysis."
        )

    timestamps = [timestamp for timestamp, _ in points]
    values = [rainfall for _, rainfall in points]
    deltas_minutes = [
        (timestamps[index] - timestamps[index - 1]).total_seconds() / 60
        for index in range(1, len(timestamps))
    ]
    inferred_interval = statistics.median(deltas_minutes) if deltas_minutes else None
    gap_count = 0
    irregular_interval_count = 0

    if inferred_interval is not None and inferred_interval > 0:
        for delta in deltas_minutes:
            if delta > inferred_interval * 1.5:
                gap_count += 1
            elif not math.isclose(delta, inferred_interval, rel_tol=0.01, abs_tol=0.01):
                irregular_interval_count += 1

    daily_totals: dict[date, float] = {}
    for timestamp, rainfall in points:
        day = timestamp.date()
        daily_totals[day] = daily_totals.get(day, 0.0) + rainfall

    return {
        "observation_count": len(points),
        "source_row_count": parsed_rows,
        "missing_rainfall_rows": missing_rainfall_rows,
        "duplicate_timestamp_count": 0,
        "start_timestamp": timestamps[0].isoformat(),
        "end_timestamp": timestamps[-1].isoformat(),
        "total_rainfall_mm": sum(values),
        "mean_interval_rainfall_mm": statistics.mean(values),
        "maximum_interval_rainfall_mm": max(values),
        "minimum_interval_rainfall_mm": min(values),
        "inferred_interval_minutes": inferred_interval,
        "gap_count": gap_count,
        "irregular_interval_count": irregular_interval_count,
        "daily_totals": [
            {"date": day.isoformat(), "rainfall_mm": round(total, 4)}
            for day, total in sorted(daily_totals.items())
        ],
        "series": [
            {"timestamp": timestamp.isoformat(), "rainfall_mm": rainfall}
            for timestamp, rainfall in points
        ],
        "quality_notes": [
            "Rainfall values are treated as accumulated depth per observation interval (mm).",
            "Blank rainfall cells are excluded from totals and summary statistics.",
            "Duplicate timestamps are rejected; correct them in the source CSV and upload again.",
            "A detected time gap does not imply zero rainfall during the missing period.",
            "Daily totals group observations by the calendar date written in each timestamp.",
        ],
    }
