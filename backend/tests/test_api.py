"""API tests for HydroScope's initial hydrology and GIS endpoints."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.hydrology import runoff_volume_m3, scs_curve_number_runoff

client = TestClient(app)

SAMPLE_POLYGON = {
    "type": "Polygon",
    "coordinates": [[
        [74.80, 34.05],
        [74.82, 34.05],
        [74.82, 34.07],
        [74.80, 34.07],
        [74.80, 34.05],
    ]],
}


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_scs_cn_runoff_known_case():
    result = scs_curve_number_runoff(100.0, 75.0)
    assert result.potential_retention_mm == pytest.approx(84.6666667)
    assert result.initial_abstraction_mm == pytest.approx(16.9333333)
    assert result.runoff_mm == pytest.approx(38.715, rel=1e-3)


def test_no_runoff_below_initial_abstraction():
    result = scs_curve_number_runoff(10.0, 75.0)
    assert result.runoff_mm == 0.0


def test_runoff_volume_conversion():
    assert runoff_volume_m3(10.0, 2.0) == pytest.approx(20_000.0)


def test_scs_endpoint_returns_assumptions_and_volume():
    response = client.post(
        "/api/v1/hydrology/scs-cn",
        json={"rainfall_mm": 100, "curve_number": 75, "area_km2": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["runoff_mm"] > 0
    assert body["runoff_volume_m3"] == pytest.approx(body["runoff_mm"] * 2_000)
    assert body["assumptions"]


def test_scs_endpoint_rejects_invalid_curve_number():
    response = client.post(
        "/api/v1/hydrology/scs-cn",
        json={"rainfall_mm": 50, "curve_number": 0},
    )
    assert response.status_code == 422


def test_geojson_area_endpoint():
    response = client.post("/api/v1/gis/area", json={"geojson": SAMPLE_POLYGON})
    assert response.status_code == 200
    body = response.json()
    assert body["area_km2"] > 0
    assert body["area_hectares"] == pytest.approx(body["area_km2"] * 100)
    assert body["geometry_type"] == "Polygon"


def test_geojson_rejects_non_polygon():
    response = client.post(
        "/api/v1/gis/area",
        json={"geojson": {"type": "Point", "coordinates": [74.8, 34.0]}},
    )
    assert response.status_code == 422
