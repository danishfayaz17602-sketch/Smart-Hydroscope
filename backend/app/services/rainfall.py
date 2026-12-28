"""Rainfall CSV ingestion and quality-control summaries."""
from __future__ import annotations

import csv
import io
import math
import statistics
from collections import Counter
from datetime import date, datetime
from typing import Any


MAX_ROWS = 10_000
REQUIRED_COLUMNS = {"timestamp", "rainfall_mm"}


class RainfallCSVError(ValueError):
    """Raised when rainfall CSV data cannot be safely interpreted."""


def _parse_timestamp(value: str, row_number: int) -> datetime:
    """Parse an ISO-8601 timestamp and require an explicit timezone."""
    try:
        normalized = value.strip()
        if normalized.endswith(("Z", "z")):
            normalized = normalized[:-1] + "+00:00"
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone is required")
        return parsed
    except (TypeError, ValueError) as exc:
        raise RainfallCSVError(
            f"Row {row_number}: timestamp must be ISO 8601 with a timezone, "
            "for example 2026-06-01T00:00:00Z"
        ) from exc


def analyse_rainfall_csv(raw_csv: str) -> dict[str, Any]:
    """Parse interval rainfall (mm) and return quality checks and daily totals.

    Required headers are timestamp and rainfall_mm. Each rainfall value must
    represent precipitation accumulated over that observation interval, not
    an instantaneous intensity. Blank rainfall cells are counted as missing
    and excluded from rainfall statistics, but their timestamps are retained
    for interval and gap analysis.
    """
    if not raw_csv.strip():
        raise RainfallCSVError("CSV file is empty")

    reader = csv.DictReader(io.StringIO(raw_csv))
    if not reader.fieldnames:
        raise RainfallCSVError("CSV header row is missing")

    normalized_names = [name.strip().lower() if name else "" for name in reader.fieldnames]
    header_counts = Counter(normalized_names)
    duplicate_required = [
        name for name in REQUIRED_COLUMNS if header_counts[name] > 1
    ]
    if duplicate_required:
        raise RainfallCSVError(
            "CSV contains duplicate required column headers: "
            + ", ".join(sorted(duplicate_required))
        )

    normalized_headers = {
        normalized: original
        for normalized, original in zip(normalized_names, reader.fieldnames)
        if normalized
    }
    missing_columns = REQUIRED_COLUMNS - set(normalized_headers)
    if missing_columns:
        raise RainfallCSVError(
            "CSV must contain columns: timestamp and rainfall_mm"
        )

    points: list[tuple[datetime, float]] = []
    all_timestamps: list[datetime] = []
    seen_timestamps: set[datetime] = set()
    missing_rainfall_rows = 0
    parsed_rows = 0

    for row_number, row in enumerate(reader, start=2):
        if row is None:
            continue
        if not any(value and value.strip() for value in row.values() if isinstance(value, str)):
            continue

        parsed_rows += 1
        if parsed_rows > MAX_ROWS:
            raise RainfallCSVError(f"CSV exceeds the {MAX_ROWS:,}-row limit")

        if None in row and any(value and value.strip() for value in (row[None] or [])):
            raise RainfallCSVError(
                f"Row {row_number}: found more values than there are CSV headers"
            )

        timestamp_text = row.get(normalized_headers["timestamp"], "")
        rainfall_text = row.get(normalized_headers["rainfall_mm"], "")
        timestamp = _parse_timestamp(timestamp_text or "", row_number)

        if timestamp in seen_timestamps:
            raise RainfallCSVError(
                f"Duplicate timestamps found at row {row_number}: {timestamp.isoformat()}. "
                "Resolve duplicate timestamps before analysis."
            )
        seen_timestamps.add(timestamp)
        all_timestamps.append(timestamp)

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
    all_timestamps.sort()
    values = [rainfall for _, rainfall in points]
    deltas_minutes = [
        (all_timestamps[index] - all_timestamps[index - 1]).total_seconds() / 60
        for index in range(1, len(all_timestamps))
    ]
    inferred_interval = (
        statistics.median(deltas_minutes) if deltas_minutes else None
    )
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

    timestamp_counts = Counter(all_timestamps)
    duplicate_timestamp_count = sum(
        count - 1 for count in timestamp_counts.values() if count > 1
    )

    return {
        "observation_count": len(points),
        "source_row_count": parsed_rows,
        "missing_rainfall_rows": missing_rainfall_rows,
        "duplicate_timestamp_count": duplicate_timestamp_count,
        "start_timestamp": all_timestamps[0].isoformat(),
        "end_timestamp": all_timestamps[-1].isoformat(),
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
            "Blank rainfall cells are excluded from rainfall totals but their timestamps are retained for interval checks.",
            "Duplicate timestamps are rejected; correct them in the source CSV and upload again.",
            "A detected time gap does not imply zero rainfall during the missing period.",
            "Timestamps must include a timezone; daily totals use the calendar date in each timestamp's stated timezone.",
        ],
    }
