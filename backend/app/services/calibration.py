"""Single-basin event calibration and chronological out-of-sample evaluation."""
import csv
import io
import math
from datetime import date, timedelta
from random import Random

import numpy as np

from app.services.hydrology import scs_curve_number_runoff

HEADERS = ["date", "rainfall_mm", "duration_hr", "runoff_mm", "peak_m3s"]


def sample_events() -> str:
    """Fictional single-basin events with deterministic variability."""
    rng = Random(345)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(HEADERS)
    for i in range(60):
        rainfall = rng.randint(12, 165)
        duration = rng.randint(2, 24)
        depth = scs_curve_number_runoff(rainfall, rng.uniform(72, 82)).runoff_mm
        peak = depth * rng.uniform(0.8, 1.2) / (duration + 3)
        writer.writerow([date(2019, 1, 1) + timedelta(days=i * 19), rainfall,
                         duration, round(depth, 3), round(peak, 3)])
    return stream.getvalue()


def _read_events(text: str) -> tuple[list[str], np.ndarray]:
    rows = csv.reader(io.StringIO(text), strict=True)
    if next(rows, None) != HEADERS:
        raise ValueError("Expected CSV headers " + ",".join(HEADERS))
    events = {}
    for line, row in enumerate(rows, 2):
        if not row:
            continue
        try:
            stamp, *values = row
            stamp = date.fromisoformat(stamp).isoformat()
            rain, hours, runoff, peak = map(float, values)
        except ValueError as exc:
            raise ValueError(f"Invalid date or event measurements on row {line}") from exc
        if stamp in events:
            raise ValueError(f"Repeated event date on row {line}")
        if not (0 < rain <= 2000 and 0.1 <= hours <= 720 and
                0 <= runoff <= rain and 0 <= peak <= 1_000_000):
            raise ValueError(f"Measurements out of range on row {line}. Check units and baseflow removal.")
        events[stamp] = [rain, hours, runoff, peak]
        if len(events) > 5000:
            raise ValueError("At most 5,000 events are supported")
    if len(events) < 20:
        raise ValueError("Supply at least 20 separate storm events for one basin")
    dates = sorted(events)
    return dates, np.array([events[day] for day in dates])


def _scores(observed, estimated):
    delta = estimated - observed
    variance = np.sum((observed - observed.mean()) ** 2)
    return {
        "mae": float(np.abs(delta).mean()),
        "rmse": math.sqrt(float(np.mean(delta ** 2))),
        "nse": float(1 - np.sum(delta ** 2) / variance) if variance > 1e-12 else None,
    }


def evaluate_events(text: str, rainfall_mm: float, duration_hr: float) -> dict:
    dates, events = _read_events(text)
    split = len(events) * 4 // 5
    train, test = events[:split], events[split:]
    if any(np.ptp(train[:, col]) < 1e-6 for col in (0, 2, 3)):
        raise ValueError("Training events need variation in rainfall, runoff and peak discharge")

    # Search integer CN using only calibration events at Ia/S = 0.2.
    def depths(rain, cn):
        retention = 25400 / cn - 254
        excess = np.maximum(rain - 0.2 * retention, 0)
        return excess ** 2 / (excess + retention)

    cn = min(range(1, 101), key=lambda k: np.mean((depths(train[:, 0], k) - train[:, 2]) ** 2))
    if not depths(train[:, 0], cn).any():
        raise ValueError("No identifiable runoff response in calibration events")

    def features(data):
        p, hours = data[:, 0], data[:, 1]
        q = depths(p, cn)
        return np.column_stack([p, hours, p / hours, q, q / hours])

    # Fixed ridge penalty. No tuning, fitting or scaling on test targets.
    x, y = features(train), train[:, 3]
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-8] = 1
    z = (x - mean) / scale
    weights = np.linalg.solve(z.T @ z + np.eye(z.shape[1]), z.T @ (y - y.mean()))

    def predict(data):
        values = y.mean() + ((features(data) - mean) / scale) @ weights
        return np.maximum(0, values)

    estimated = predict(test)
    runoff = depths(test[:, 0], cn)
    query = np.array([[rainfall_mm, duration_hr]])
    outside = np.any((features(query) < x.min(axis=0)) | (features(query) > x.max(axis=0)))
    return {
        "method": "SCS-CN (Ia/S = 0.2) and standardized ridge regression (alpha = 1)",
        "training_count": split, "training_end": dates[split - 1], "test_count": len(test),
        "curve_number": cn, "runoff_mm": _scores(test[:, 2], runoff),
        "peak_m3s": _scores(test[:, 3], estimated),
        "baseline_peak_m3s": _scores(test[:, 3], np.full(len(test), y.mean())),
        "scenario": {"rainfall_mm": rainfall_mm, "duration_hr": duration_hr,
                     "peak_m3s": float(predict(query)[0]),
                     "runoff_mm": float(depths(rainfall_mm, cn)), "extrapolated": bool(outside)},
        "validation": [
            {"date": day, "measured_peak_m3s": float(row[3]), "estimated_peak_m3s": float(peak),
             "measured_runoff_mm": float(row[2]), "estimated_runoff_mm": float(q)}
            for day, row, peak, q in zip(dates[split:], test, estimated, runoff)
        ],
        "warning": "One basin only. A chronological holdout is not independent field verification.",
    }
