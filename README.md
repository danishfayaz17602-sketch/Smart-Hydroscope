# HydroScope
## Intelligent Watershed and Flood Analytics Platform

HydroScope is an extensible, geospatial water-resources analytics platform. Its first release focuses on transparent rainfall–runoff calculations and catchment geometry analysis, with a path toward raster terrain processing, rainfall data ingestion, calibrated hydrologic models, and flood scenario workflows.

> **Engineering status:** MVP / decision-support prototype. Outputs are not a substitute for a validated hydrologic or hydraulic study, official flood warning, or professional engineering judgement.

## MVP capabilities

- SCS Curve Number event runoff calculation with explicit assumptions and unit-safe runoff-volume conversion.
- GeoJSON Polygon and MultiPolygon area calculation using geodesic measurements (WGS84).
- REST API built with FastAPI and an interactive React dashboard.
- Catchment boundary preview on an OpenStreetMap basemap.
- Automated backend tests and a reproducible local development setup.

## Technology

| Layer | Technology |
|---|---|
| Frontend | React, Vite, Leaflet |
| API | Python, FastAPI, Pydantic |
| Geospatial | Shapely, pyproj; Rasterio/GeoPandas planned |
| Data store | PostgreSQL + PostGIS (compose profile; data persistence foundation) |
| Testing | pytest, Vitest |
| Delivery | Docker, GitHub Actions |

## Run locally

### Requirements
- Python 3.11+
- Node.js 20+
- Docker Desktop / Docker Engine (optional; for PostGIS)

### 1. Start the API

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### 2. Start the frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite (normally http://localhost:5173). The Vite development server proxies `/api` requests to the API.

### 3. Optional PostGIS service

From the repository root:

```bash
docker compose up -d database
```

Connection defaults are documented in `.env.example`. The MVP calculations are stateless and do not require the database to run.

## API endpoints

- `GET /api/v1/health` — health status and API version.
- `POST /api/v1/hydrology/scs-cn` — event runoff depth and volume.
- `POST /api/v1/gis/area` — geodesic catchment area from a GeoJSON geometry or Feature.

## Hydrology method and units

The SCS-CN method uses:

- \(S = 25400/CN - 254\) mm
- \(I_a = 0.2S\) mm (the conventional initial-abstraction ratio used in this MVP)
- \(Q = (P-I_a)^2/(P-I_a+S)\) when \(P>I_a\), otherwise \(Q=0\)

Here, (P) is event precipitation (mm), (CN) is the dimensionless curve number, and (Q) is direct-runoff depth (mm). Runoff volume is (Q \times A \times 1000) m³ when catchment area (A) is in km².

The user must select a curve number appropriate to land use, hydrologic soil group, and antecedent moisture conditions. HydroScope does not infer or validate CN automatically.

## Engineering and data quality

- GeoJSON input is interpreted as WGS84 longitude/latitude coordinates (EPSG:4326).
- Polygon area is computed geodesically on the WGS84 ellipsoid, not by treating degrees as planar units.
- Check source, timestamp, spatial resolution, missing values, units, and licensing before importing rainfall or terrain data.
- Do not use demonstration data as observed rainfall or measured discharge.
- Any future flood-depth or warning workflow must be calibrated and validated against suitable observations and reviewed by qualified professionals.

## Project structure

```text
backend/    FastAPI service, hydrology and geospatial domain logic, tests
frontend/   React dashboard, runoff calculator and catchment map
.github/    Continuous integration
```

## Roadmap

1. MVP: SCS-CN runoff and catchment geometry.
2. Rainfall CSV ingestion, validation, and temporal summaries.
3. DEM conditioning, flow direction/accumulation, and watershed delineation.
4. Hydrograph generation and documented model choices.
5. Calibration/validation workflows and uncertainty reporting.
6. Flood scenario comparison with appropriate hydraulic modelling and clear limitations.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Keep calculations unit-tested, document assumptions, and never label an unvalidated estimate as a forecast or warning.
