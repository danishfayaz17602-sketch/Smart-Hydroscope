"""API and service tests for HydroScope."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.hydrology import runoff_volume_m3, scs_curve_number_runoff
from app.services.rainfall import RainfallCSVError, analyse_rainfall_csv
from app.services.dem import DEMError, analyse_dem_watershed, create_demo_dem

client = TestClient(app)

SAMPLE_POLYGON = {
    "type": "Polygon",
    "coordinates": [[
        [74.80, 34.05], [74.82, 34.05], [74.82, 34.07],
        [74.80, 34.07], [74.80, 34.05],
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
    assert result.runoff_mm == pytest.approx(41.1371489)


def test_no_runoff_below_initial_abstraction():
    assert scs_curve_number_runoff(10.0, 75.0).runoff_mm == 0.0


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


def test_geojson_polygon_hole_is_subtracted_from_area():
    polygon_with_hole = {
        "type": "Polygon",
        "coordinates": [
            [[74.80, 34.05], [74.84, 34.05], [74.84, 34.09], [74.80, 34.09], [74.80, 34.05]],
            [[74.81, 34.06], [74.83, 34.06], [74.83, 34.08], [74.81, 34.08], [74.81, 34.06]],
        ],
    }
    outer = client.post("/api/v1/gis/area", json={"geojson": SAMPLE_POLYGON}).json()
    with_hole = client.post("/api/v1/gis/area", json={"geojson": polygon_with_hole})
    assert with_hole.status_code == 200
    assert with_hole.json()["area_km2"] < 5 * outer["area_km2"]


def test_geojson_rejects_non_polygon():
    response = client.post(
        "/api/v1/gis/area",
        json={"geojson": {"type": "Point", "coordinates": [74.8, 34.0]}},
    )
    assert response.status_code == 422


def test_geojson_rejects_coordinates_outside_wgs84_bounds():
    response = client.post(
        "/api/v1/gis/area",
        json={"geojson": {"type": "Polygon", "coordinates": [[[200, 95], [201, 95], [201, 96], [200, 95]]]}},
    )
    assert response.status_code == 422


def test_rainfall_csv_summary_and_daily_totals():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,2.5
2026-06-01T01:00:00Z,0
2026-06-01T02:00:00Z,1.5
2026-06-02T00:00:00Z,4
"""
    result = analyse_rainfall_csv(csv_text)
    assert result["observation_count"] == 4
    assert result["total_rainfall_mm"] == pytest.approx(8.0)
    assert result["maximum_interval_rainfall_mm"] == pytest.approx(4.0)
    assert result["daily_totals"] == [
        {"date": "2026-06-01", "rainfall_mm": 4.0},
        {"date": "2026-06-02", "rainfall_mm": 4.0},
    ]
    assert result["gap_count"] == 1


def test_rainfall_csv_counts_blank_values_without_treating_them_as_zero():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,2
2026-06-01T01:00:00Z,
2026-06-01T02:00:00Z,3
"""
    result = analyse_rainfall_csv(csv_text)
    assert result["missing_rainfall_rows"] == 1
    assert result["total_rainfall_mm"] == pytest.approx(5.0)
    assert result["observation_count"] == 2


def test_rainfall_csv_rejects_duplicate_timestamps():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,2
2026-06-01T00:00:00Z,3
"""
    with pytest.raises(RainfallCSVError, match="Duplicate timestamps"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_csv_rejects_negative_values():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,-0.1
"""
    with pytest.raises(RainfallCSVError, match="non-negative"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_csv_rejects_invalid_timestamp():
    csv_text = """timestamp,rainfall_mm
not-a-date,2
"""
    with pytest.raises(RainfallCSVError, match="ISO 8601"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_csv_api_upload():
    csv_bytes = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,1.5
2026-06-01T01:00:00Z,2.5
""".encode("utf-8")
    response = client.post(
        "/api/v1/rainfall/analyse",
        files={"file": ("rainfall.csv", csv_bytes, "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["total_rainfall_mm"] == pytest.approx(4.0)


def test_rainfall_csv_api_rejects_wrong_file_type():
    response = client.post(
        "/api/v1/rainfall/analyse",
        files={"file": ("rainfall.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 422



def test_bundled_demo_rainfall_dataset_is_analysable():
    sample_path = Path(__file__).parents[1] / "data" / "sample_rainfall.csv"
    result = analyse_rainfall_csv(sample_path.read_text(encoding="utf-8"))
    assert result["observation_count"] == 48
    assert result["daily_totals"][0]["date"] == "2026-06-01"
    assert result["daily_totals"][1]["date"] == "2026-06-02"
    assert result["gap_count"] == 0



def test_rainfall_rejects_duplicate_timestamp_even_when_one_value_is_missing():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,
2026-06-01T00:00:00Z,2
"""
    with pytest.raises(RainfallCSVError, match="Duplicate timestamps"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_requires_timezone_aware_timestamps():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00,2
"""
    with pytest.raises(RainfallCSVError, match="with a timezone"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_rejects_duplicate_required_headers():
    csv_text = """timestamp,rainfall_mm,rainfall_mm
2026-06-01T00:00:00Z,2,3
"""
    with pytest.raises(RainfallCSVError, match="duplicate required column headers"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_rejects_extra_csv_values():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,2,unexpected
"""
    with pytest.raises(RainfallCSVError, match="more values than there are CSV headers"):
        analyse_rainfall_csv(csv_text)


def test_rainfall_demo_endpoint_returns_labeled_synthetic_data():
    response = client.get("/api/v1/rainfall/demo")
    assert response.status_code == 200
    body = response.json()
    assert body["observation_count"] == 48
    assert body["dataset_label"].startswith("Synthetic demonstration")
    assert len(body["daily_totals"]) == 2


def test_rainfall_api_rejects_oversized_upload():
    response = client.post(
        "/api/v1/rainfall/analyse",
        files={"file": ("large.csv", b"x" * (2_000_001), "text/csv")},
    )
    assert response.status_code == 413



def test_missing_rainfall_timestamp_still_participates_in_gap_detection():
    csv_text = """timestamp,rainfall_mm
2026-06-01T00:00:00Z,1
2026-06-01T01:00:00Z,
2026-06-01T02:00:00Z,2
2026-06-01T05:00:00Z,3
"""
    result = analyse_rainfall_csv(csv_text)
    assert result["missing_rainfall_rows"] == 1
    assert result["observation_count"] == 3
    assert result["inferred_interval_minutes"] == pytest.approx(60)
    assert result["gap_count"] == 1


def test_rainfall_sample_csv_download_endpoint():
    response = client.get("/api/v1/rainfall/sample.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "hydroscope-sample-rainfall.csv" in response.headers["content-disposition"]
    assert response.text.startswith("timestamp,rainfall_mm")



def test_synthetic_dem_watershed_has_valid_area_and_geojson():
    dem_bytes, longitude, latitude = create_demo_dem()
    result = analyse_dem_watershed(dem_bytes, longitude, latitude, snap_distance_cells=2)
    assert result["area_km2"] > 0
    assert result["watershed_cells"] > 0
    assert result["outlet_flow_accumulation_cells"] >= result["watershed_cells"]
    assert result["geometry"]["type"] in {"Polygon", "MultiPolygon"}
    assert -180 <= result["snapped_outlet"]["longitude"] <= 180
    assert -90 <= result["snapped_outlet"]["latitude"] <= 90


def test_synthetic_dem_demo_endpoint_is_labeled():
    response = client.get("/api/v1/gis/dem/demo")
    assert response.status_code == 200
    body = response.json()
    assert body["dataset_label"].startswith("Synthetic DEM demonstration")
    assert body["area_km2"] > 0
    assert body["geometry"]["type"] in {"Polygon", "MultiPolygon"}


def test_dem_rejects_empty_bytes():
    with pytest.raises(DEMError, match="empty"):
        analyse_dem_watershed(b"", 74.88, 34.08)


def test_dem_rejects_invalid_pour_point():
    dem_bytes, _, _ = create_demo_dem()
    with pytest.raises(DEMError, match="valid WGS84"):
        analyse_dem_watershed(dem_bytes, 200, 34.08)


def test_dem_api_rejects_non_geotiff_upload():
    response = client.post(
        "/api/v1/gis/dem/watershed",
        files={"file": ("terrain.csv", b"not a raster", "text/csv")},
    )
    assert response.status_code == 422



def test_dem_api_accepts_generated_geotiff_upload():
    dem_bytes, longitude, latitude = create_demo_dem()
    response = client.post(
        "/api/v1/gis/dem/watershed",
        params={
            "outlet_longitude": longitude,
            "outlet_latitude": latitude,
            "snap_distance_cells": 2,
        },
        files={"file": ("synthetic-dem.tif", dem_bytes, "image/tiff")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["area_km2"] > 0
    assert body["geometry"]["type"] in {"Polygon", "MultiPolygon"}


def test_dem_rejects_snap_radius_above_limit():
    dem_bytes, longitude, latitude = create_demo_dem()
    with pytest.raises(DEMError, match="between 0 and 10"):
        analyse_dem_watershed(dem_bytes, longitude, latitude, snap_distance_cells=11)


from app.services.hydrograph import HydrographError, generate_event_hydrograph, compare_rainfall_scenarios


SAMPLE_HYETOGRAPH = [
    {"timestamp": "2026-06-01T00:00:00Z", "rainfall_mm": 2.0},
    {"timestamp": "2026-06-01T01:00:00Z", "rainfall_mm": 12.0},
    {"timestamp": "2026-06-01T02:00:00Z", "rainfall_mm": 8.0},
    {"timestamp": "2026-06-01T03:00:00Z", "rainfall_mm": 1.0},
]


def test_event_hydrograph_has_positive_peak_and_volume():
    result = generate_event_hydrograph(SAMPLE_HYETOGRAPH, 25.0, 75.0, 3.0)
    assert result["peak_discharge_m3s"] > 0
    assert result["runoff_volume_m3"] > 0
    assert len(result["series"]) > 10
    assert result["series"][0]["discharge_m3s"] == 0
    assert result["method"].startswith("Cumulative SCS-CN")


def test_hydrograph_rejects_irregular_rainfall_intervals():
    rainfall = [
        {"timestamp": "2026-06-01T00:00:00Z", "rainfall_mm": 1},
        {"timestamp": "2026-06-01T01:00:00Z", "rainfall_mm": 2},
        {"timestamp": "2026-06-01T03:00:00Z", "rainfall_mm": 3},
    ]
    with pytest.raises(HydrographError, match="regularly spaced"):
        generate_event_hydrograph(rainfall, 2, 75, 2)


def test_rainfall_scenarios_have_monotonically_increasing_runoff():
    result = compare_rainfall_scenarios(
        SAMPLE_HYETOGRAPH, 25, 75, 3, multipliers=[0.5, 1, 1.5, 2]
    )
    volumes = [scenario["runoff_volume_m3"] for scenario in result["scenarios"]]
    peaks = [scenario["peak_discharge_m3s"] for scenario in result["scenarios"]]
    assert volumes == sorted(volumes)
    assert peaks == sorted(peaks)
    assert len(result["scenarios"]) == 4


def test_hydrograph_endpoint_and_scenario_endpoint():
    payload = {
        "rainfall_series": SAMPLE_HYETOGRAPH,
        "area_km2": 25,
        "curve_number": 75,
        "time_of_concentration_hr": 3,
    }
    hydrograph = client.post("/api/v1/hydrology/hydrograph", json=payload)
    assert hydrograph.status_code == 200
    assert hydrograph.json()["peak_discharge_m3s"] > 0

    scenarios = client.post("/api/v1/hydrology/scenarios", json=payload)
    assert scenarios.status_code == 200
    assert len(scenarios.json()["scenarios"]) == 5


def test_hydrograph_endpoint_rejects_timezone_naive_timestamp():
    payload = {
        "rainfall_series": [
            {"timestamp": "2026-06-01T00:00:00", "rainfall_mm": 1},
            {"timestamp": "2026-06-01T01:00:00Z", "rainfall_mm": 2},
        ],
        "area_km2": 2,
        "curve_number": 75,
        "time_of_concentration_hr": 2,
    }
    response = client.post("/api/v1/hydrology/hydrograph", json=payload)
    assert response.status_code == 422


def test_history_endpoint_returns_clear_error_when_database_is_not_configured(monkeypatch):
    from app.services.persistence import PersistenceUnavailable

    def no_database():
        raise PersistenceUnavailable("database not configured")

    monkeypatch.setattr("app.services.persistence._database_url", no_database)
    response = client.get("/api/v1/history")
    assert response.status_code == 503
    assert "database not configured" in response.json()["detail"]


def test_history_rejects_invalid_limit():
    response = client.get("/api/v1/history?limit=0")
    assert response.status_code == 422


def test_history_saves_and_reads_snapshot_when_postgis_is_configured():
    import os

    if not os.getenv("DATABASE_URL"):
        pytest.skip("PostGIS integration test requires DATABASE_URL")
    payload = {
        "analysis_type": "combined",
        "payload": {"generated_at": "2026-12-28T00:00:00Z", "runoff_analysis": {"runoff_mm": 12.5}},
    }
    saved = client.post("/api/v1/history", json=payload)
    assert saved.status_code == 201
    saved_item = saved.json()
    assert saved_item["analysis_type"] == "combined"
    assert saved_item["id"] > 0

    history = client.get("/api/v1/history?limit=5")
    assert history.status_code == 200
    assert any(item["id"] == saved_item["id"] for item in history.json()["items"])
