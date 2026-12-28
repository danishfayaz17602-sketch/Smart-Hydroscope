"""Experimental endpoints for event models and hydraulics."""
import csv
from hashlib import sha256

from fastapi import APIRouter, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from app.services.calibration import evaluate_events, sample_events
from app.services.dem import DEMError, analyse_dem_watershed, create_demo_dem
from app.services.hydraulics import channel_capacity

router = APIRouter(prefix="/api/v1", tags=["Experimental analysis"])


class Channel(BaseModel):
    width_m: float = Field(ge=0.01, le=10000)
    depth_m: float = Field(ge=0.01, le=100)
    slope: float = Field(gt=0, le=1)
    roughness: float = Field(ge=0.01, le=0.3)
    peak_m3s: float = Field(ge=0, le=1_000_000)


@router.post("/hydraulics/channel")
def channel(request: Channel):
    values = request.model_dump()
    return {"inputs": values, **channel_capacity(**values)}


@router.get("/models/sample.csv")
def event_sample():
    return Response(sample_events(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="synthetic-events.csv"'})


def read_upload(file, suffixes, limit):
    if not (file.filename or "").lower().endswith(suffixes):
        raise HTTPException(422, "Check the uploaded file type")
    raw = file.file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"Upload exceeds {limit:,} bytes")
    return raw


@router.post("/models/evaluate")
def event_model(rainfall_mm: float = Query(ge=0.01, le=2000),
                duration_hr: float = Query(ge=0.1, le=720),
                file: UploadFile | None = File(None)):
    sample = sample_events()
    raw = read_upload(file, ".csv", 1_000_000) if file else sample.encode()
    try:
        text = raw.decode("utf-8-sig")
        result = evaluate_events(text, rainfall_mm, duration_hr)
    except (UnicodeError, csv.Error) as exc:
        raise HTTPException(422, "Expected a UTF-8 event CSV") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    demo = text.splitlines() == sample.splitlines()
    result["dataset_label"] = "Synthetic demonstration events" if demo else "User-supplied events · unverified"
    result["dataset_sha256"] = sha256(raw).hexdigest()
    return result


@router.post("/hydraulics/surface")
def surface_model(excess_mm: float = Query(ge=0, le=500),
                  minutes: int = Query(ge=1, le=60),
                  roughness: float = Query(ge=0.01, le=0.3),
                  outlet_longitude: float | None = Query(None, ge=-180, le=180),
                  outlet_latitude: float | None = Query(None, ge=-90, le=90),
                  snap_distance_cells: int = Query(3, ge=0, le=10),
                  file: UploadFile | None = File(None)):
    if file:
        if outlet_longitude is None or outlet_latitude is None:
            raise HTTPException(422, "Supply both outlet coordinates for a DEM")
        raw = read_upload(file, (".tif", ".tiff"), 50 * 1024 * 1024)
    else:
        raw, outlet_longitude, outlet_latitude = create_demo_dem()
    try:
        result = analyse_dem_watershed(
            raw, outlet_longitude, outlet_latitude, snap_distance_cells,
            surface=dict(excess_mm=excess_mm, minutes=minutes, roughness=roughness),
        )
    except DEMError as exc:
        raise HTTPException(422, str(exc)) from exc
    result["dataset_label"] = "User-supplied DEM · unverified" if file else "Synthetic valley DEM"
    result["dataset_sha256"] = sha256(raw).hexdigest()
    return result
