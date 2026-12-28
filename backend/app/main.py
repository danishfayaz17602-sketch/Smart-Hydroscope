"""HydroScope FastAPI application."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import (
    CatchmentAreaRequest,
    CatchmentAreaResponse,
    SCSCNRequest,
    SCSCNResponse,
)
from app.services.geospatial import GeoJSONError, geodesic_catchment_measurements
from app.services.hydrology import runoff_volume_m3, scs_curve_number_runoff

app = FastAPI(
    title="HydroScope API",
    description="Watershed geometry and transparent rainfall-runoff calculations.",
    version="0.1.0",
)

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
