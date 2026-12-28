"""HydroScope FastAPI application."""
import os
import secrets

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.security import HTTPBasic
from fastapi.responses import JSONResponse

from app.experiments import router as experiments
from fastapi.responses import Response
import json
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import (
    CatchmentAreaRequest,
    CatchmentAreaResponse,
    SCSCNRequest,
    SCSCNResponse,
    HydrographRequest,
    ScenarioRequest,
    AnalysisSaveRequest,
)
from app.services.geospatial import GeoJSONError, geodesic_catchment_measurements
from app.services.dem import DEMError, analyse_dem_watershed, create_demo_dem
from app.services.hydrology import runoff_volume_m3, scs_curve_number_runoff
from app.services.hydrograph import HydrographError, generate_event_hydrograph, compare_rainfall_scenarios
from app.services.rainfall import RainfallCSVError, analyse_rainfall_csv
from app.services.persistence import PersistenceUnavailable, save_analysis, list_analyses

app = FastAPI(
    title="HydroScope API",
    description="Rainfall quality control, DEM watershed delineation, event hydrographs, scenarios, and PostGIS analysis history.",
    version="0.4.0",
)

app.include_router(experiments)
basic = HTTPBasic(auto_error=False)


@app.middleware("http")
async def protect_workspace(request: Request, call_next):
    """Optional shared-operator gate. Keep the health check public for Compose."""
    password = os.getenv("HYDROSCOPE_PASSWORD", "")
    if password and request.url.path != "/api/v1/health":
        if len(password) < 16 or not password.isascii() or not password.strip():
            return JSONResponse({"detail": "Workspace password configuration is invalid"}, 503)
        if request.method == "POST" and request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site submission refused"}, 403)
        try:
            credentials = await basic(request)
        except HTTPException:
            credentials = None
        if not (credentials and secrets.compare_digest(credentials.username, "operator")
                and secrets.compare_digest(credentials.password, password)):
            return JSONResponse({"detail": "Operator sign-in required"}, 401,
                                headers={"WWW-Authenticate": 'Basic realm="HydroScope"'})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "HydroScope API", "version": app.version}


@app.post("/api/v1/hydrology/scs-cn", response_model=SCSCNResponse)
def calculate_scs_cn(request: SCSCNRequest) -> SCSCNResponse:
    result = scs_curve_number_runoff(
        rainfall_mm=request.rainfall_mm,
        curve_number=request.curve_number,
        initial_abstraction_ratio=request.initial_abstraction_ratio,
    )
    volume = (
        runoff_volume_m3(result.runoff_mm, request.area_km2)
        if request.area_km2 is not None else None
    )
    runoff_fraction = (
        result.runoff_mm / request.rainfall_mm if request.rainfall_mm > 0 else 0.0
    )
    return SCSCNResponse(
        method="SCS Curve Number",
        rainfall_mm=request.rainfall_mm,
        curve_number=request.curve_number,
        potential_retention_mm=result.potential_retention_mm,
        initial_abstraction_mm=result.initial_abstraction_mm,
        runoff_mm=result.runoff_mm,
        runoff_fraction=runoff_fraction,
        area_km2=request.area_km2,
        runoff_volume_m3=volume,
        assumptions=[
            f"Initial abstraction ratio Ia/S = {request.initial_abstraction_ratio:g}.",
            "A single spatially uniform rainfall event is assumed.",
            "Curve Number is supplied by the user; it is not inferred from land cover or soil data.",
            "The method estimates event direct-runoff depth, not a discharge hydrograph or flood level.",
        ],
    )


@app.post("/api/v1/gis/area", response_model=CatchmentAreaResponse)
def calculate_catchment_area(request: CatchmentAreaRequest) -> CatchmentAreaResponse:
    try:
        result = geodesic_catchment_measurements(request.geojson)
    except GeoJSONError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return CatchmentAreaResponse(
        **result,
        measurement="Geodesic area and perimeter on the WGS84 ellipsoid",
        crs_assumption="EPSG:4326; coordinates interpreted as [longitude, latitude]",
    )



@app.post("/api/v1/rainfall/analyse")
async def analyse_rainfall(file: UploadFile = File(...)) -> dict:
    """Analyse an uploaded CSV containing timestamp and rainfall_mm columns."""
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=422, detail="Upload a .csv file")

    try:
        raw_bytes = await file.read(2_000_001)
    finally:
        await file.close()
    if len(raw_bytes) > 2_000_000:
        raise HTTPException(status_code=413, detail="CSV file must be 2 MB or smaller")

    try:
        csv_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail="CSV must use UTF-8 text encoding",
        ) from exc

    try:
        return analyse_rainfall_csv(csv_text)
    except RainfallCSVError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/rainfall/demo")
def analyse_demo_rainfall() -> dict:
    """Analyse the bundled synthetic rainfall series for dashboard demonstration."""
    from pathlib import Path

    sample_path = Path(__file__).resolve().parents[1] / "data" / "sample_rainfall.csv"
    try:
        csv_text = sample_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Demo rainfall dataset is unavailable") from exc
    try:
        result = analyse_rainfall_csv(csv_text)
    except RainfallCSVError as exc:
        raise HTTPException(status_code=500, detail="Bundled demo rainfall dataset failed validation") from exc
    result["dataset_label"] = "Synthetic demonstration dataset — not observed rainfall"
    return result



@app.get("/api/v1/rainfall/sample.csv")
def download_sample_rainfall() -> Response:
    """Download the bundled synthetic hourly rainfall CSV."""
    from pathlib import Path

    sample_path = Path(__file__).resolve().parents[1] / "data" / "sample_rainfall.csv"
    try:
        content = sample_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Sample rainfall CSV is unavailable") from exc
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="hydroscope-sample-rainfall.csv"'},
    )



@app.post("/api/v1/gis/dem/watershed")
async def delineate_dem_watershed(
    file: UploadFile = File(...),
    outlet_longitude: float = 74.88,
    outlet_latitude: float = 34.08,
    snap_distance_cells: int = 3,
) -> dict:
    """Delineate a watershed from a projected metre-based GeoTIFF DEM."""
    filename = (file.filename or "").lower()
    if not filename.endswith((".tif", ".tiff")):
        raise HTTPException(status_code=422, detail="Upload a GeoTIFF DEM (.tif or .tiff)")
    try:
        dem_bytes = await file.read(50 * 1024 * 1024 + 1)
    finally:
        await file.close()
    if len(dem_bytes) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="DEM file must be 50 MB or smaller")
    try:
        return analyse_dem_watershed(
            dem_bytes,
            outlet_longitude=outlet_longitude,
            outlet_latitude=outlet_latitude,
            snap_distance_cells=snap_distance_cells,
        )
    except DEMError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/gis/dem/demo")
def demo_dem_watershed() -> dict:
    """Run watershed delineation on a generated synthetic terrain raster."""
    try:
        dem_bytes, longitude, latitude = create_demo_dem()
        result = analyse_dem_watershed(
            dem_bytes,
            outlet_longitude=longitude,
            outlet_latitude=latitude,
            snap_distance_cells=2,
        )
    except DEMError as exc:
        raise HTTPException(status_code=500, detail=f"Synthetic DEM analysis failed: {exc}") from exc
    result["dataset_label"] = "Synthetic DEM demonstration — not a surveyed terrain model"
    return result



@app.post("/api/v1/hydrology/hydrograph")
def create_hydrograph(request: HydrographRequest) -> dict:
    """Generate a direct-runoff event hydrograph from interval rainfall."""
    try:
        return generate_event_hydrograph(
            [item.model_dump() for item in request.rainfall_series],
            area_km2=request.area_km2,
            curve_number=request.curve_number,
            time_of_concentration_hr=request.time_of_concentration_hr,
            initial_abstraction_ratio=request.initial_abstraction_ratio,
        )
    except HydrographError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/hydrology/scenarios")
def analyse_rainfall_scenarios(request: ScenarioRequest) -> dict:
    """Compare peak discharge and runoff volume under rainfall-depth multipliers."""
    try:
        return compare_rainfall_scenarios(
            [item.model_dump() for item in request.rainfall_series],
            area_km2=request.area_km2,
            curve_number=request.curve_number,
            time_of_concentration_hr=request.time_of_concentration_hr,
            multipliers=request.rainfall_multipliers,
            initial_abstraction_ratio=request.initial_abstraction_ratio,
        )
    except HydrographError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc



@app.post("/api/v1/history", status_code=201)
def save_analysis_snapshot(request: AnalysisSaveRequest) -> dict:
    """Persist an analysis snapshot when DATABASE_URL is configured."""
    if len(json.dumps(request.payload, separators=(",", ":"))) > 1_000_000:
        raise HTTPException(status_code=413, detail="Analysis snapshot must be 1 MB or smaller")
    try:
        return save_analysis(request.analysis_type, request.payload)
    except PersistenceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/v1/history")
def get_analysis_history(limit: int = 20) -> dict:
    """List the most recent saved analyses."""
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100")
    try:
        items = list_analyses(limit)
        return {"items": items, "count": len(items)}
    except PersistenceUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
