import base64
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile

from app.main import app
from app.services.calibration import evaluate_events, sample_events
from app.services.dem import create_demo_dem
from app.services.hydraulics import route_grid

client = TestClient(app)
model = "/api/v1/models/evaluate?rainfall_mm=85&duration_hr=8"
surface = "/api/v1/hydraulics/surface?excess_mm=45&minutes=10&roughness=0.04"


def test_demo_and_reuploaded_sample_are_labeled():
    sample = client.get("/api/v1/models/sample.csv").content
    result = client.post(model).json()
    assert result["dataset_label"].startswith("Synthetic")
    assert client.post(model, files={"file": ("events.csv", sample)}).json() == result
    assert result["training_count"] == 48 and result["test_count"] == 12
    assert 72 <= result["curve_number"] <= 82
    assert 0 < result["peak_m3s"]["rmse"] < result["baseline_peak_m3s"]["rmse"]
    assert result["training_end"] < result["validation"][0]["date"]


def test_no_holdout_leakage():
    lines = sample_events().splitlines()
    original = evaluate_events("\n".join(lines), 250, 6)
    for i in range(49, len(lines)):
        lines[i] = ",".join(lines[i].split(",")[:3]) + ",0,20"
    changed = evaluate_events("\n".join(lines[:1] + lines[:0:-1]), 250, 6)
    assert original["scenario"] == changed["scenario"]
    assert original["curve_number"] == changed["curve_number"]
    assert changed["scenario"]["extrapolated"]
    assert changed["peak_m3s"]["nse"] is None
    assert changed["peak_m3s"]["rmse"] != original["peak_m3s"]["rmse"]


@pytest.mark.parametrize("bad", ["", "2020-01-01,NaN,1,0,1", "2020-01-01,3,2,4,1",
                                 "2019-01-01,8,2,2,1", "bad,2,1,0,0"])
def test_invalid_events(bad):
    text = sample_events() + bad if bad else sample_events().splitlines()[0]
    assert client.post(model, files={"file": ("events.csv", text)}).status_code == 422


def test_channel_and_invalid_slope():
    data = dict(width_m=4, depth_m=2, slope=0.01, roughness=0.04, peak_m3s=21)
    result = client.post("/api/v1/hydraulics/channel", json=data).json()
    assert result["capacity_m3s"] == pytest.approx(20)
    assert result["margin_m3s"] == pytest.approx(-1)
    data["slope"] = 0
    assert client.post("/api/v1/hydraulics/channel", json=data).status_code == 422


def test_depth_raster_balance_and_projection():
    result = client.post(surface).json()
    assert result["dataset_label"].startswith("Synthetic")
    data = result["surface"]
    balance = data["balance"]
    assert abs(balance["balance_error_m3"]) < 1e-6
    assert balance["input_m3"] == pytest.approx(result["area_km2"] * 45000)
    assert balance["drained_m3"] > 0
    with MemoryFile(base64.b64decode(data["geotiff_base64"])) as mem, mem.open() as grid:
        assert grid.crs.to_epsg() == 32643
        depths = grid.read(1, masked=True)
        assert depths.count() == result["watershed_cells"]
        assert depths.max() == pytest.approx(data["maximum_depth_m"])
        assert depths.min() >= 0
        assert depths.max() > 0.045


def test_dry_upload_and_required_coordinates():
    raw, lon, lat = create_demo_dem()
    files = {"file": ("sample.tif", raw)}
    assert client.post(surface, files=files).status_code == 422
    path = surface.replace("mm=45", "mm=0") + f"&outlet_longitude={lon}&outlet_latitude={lat}"
    assert client.post(path, files=files).json()["surface"]["maximum_depth_m"] == 0
    assert client.post(path.replace("minutes=10", "minutes=100")).status_code == 422


def test_flat_basin_symmetry_and_conservation():
    z = np.zeros((6, 7))
    peak, balance = route_grid(z, np.ones_like(z, dtype=bool), (5, 3), 5, 10, 20, 5, 0.03)
    assert np.allclose(peak, peak[:, ::-1])
    assert balance["input_m3"] == pytest.approx(42)
    assert math.isclose(balance["drained_m3"] + balance["stored_m3"], 42)


def test_operator_gate(monkeypatch):
    password = "operator-test-string"
    monkeypatch.setenv("HYDROSCOPE_PASSWORD", password)
    assert client.get("/api/v1/health").status_code == 200
    for path in ("/api/v1/history", "/docs", "/api/v1/rainfall/demo", "/openapi.json"):
        assert client.get(path).status_code == 401
    assert client.post(model, auth=("operator", "bad")).status_code == 401
    assert client.post(model, headers={"Authorization": "Basic malformed"}).status_code == 401
    auth = ("operator", password)
    assert client.post(model, auth=auth).status_code == 200
    assert client.post(model, auth=auth, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    monkeypatch.setenv("HYDROSCOPE_PASSWORD", "short")
    assert client.post(model).status_code == 503


def test_drainage_segments_are_wgs84_and_bounded():
    result = client.get("/api/v1/gis/dem/demo").json()
    paths = result["streams"]["coordinates"]
    assert result["streams"]["type"] == "MultiLineString"
    assert 0 < len(paths) == result["stream_segments"] <= 2000
    assert result["drainage_density_km_per_km2"] > 0
    assert all(74 < lon < 75 and 34 < lat < 35 for line in paths for lon, lat in line)
