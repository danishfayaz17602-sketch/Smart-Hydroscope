# HydroScope architecture

## System context

HydroScope is a browser-based watershed analytics workspace. It accepts user-supplied rainfall CSV, GeoJSON catchment boundaries, and projected GeoTIFF DEMs. Hydrologic and geospatial calculations run in a Python API; the React client presents maps, charts, quality checks, and exports.

```text
Browser (React + Vite + Leaflet)
          |
          | HTTP /api/*
          v
FastAPI application
  |       |        |
  |       |        +-- DEM service: Rasterio / NumPy / D8
  |       +----------- Hydrograph service: SCS-CN + NRCS UH
  +------------------- Rainfall / catchment / runoff services
          |
          | psycopg / JSONB
          v
PostgreSQL + PostGIS
  analysis_runs (snapshot history)
```

## Backend modules

- `app/main.py`: HTTP routes, request parsing, and error mapping.
- `app/schemas.py`: Pydantic input validation and API contracts.
- `services/rainfall.py`: CSV parsing, timestamp checks, rainfall quality summary.
- `services/hydrology.py`: event SCS Curve Number runoff and volume.
- `services/hydrograph.py`: incremental effective rainfall, dimensionless unit-hydrograph convolution, and rainfall sensitivity scenarios.
- `services/geospatial.py`: WGS84 geodesic polygon measurements.
- `services/dem.py`: DEM validation, Priority-Flood conditioning, D8 flow routing, accumulation, and basin polygon extraction.
- `app/experiments.py` exposes the experimental API. Synchronous workers handle bounded calibration and raster jobs.
- `services/calibration.py` validates independent storm events, fits a CN and a standardized ridge model in memory, then evaluates on later storms.
- `services/hydraulics.py` calculates channel capacity, routes rainfall excess on a DEM mask and returns a georeferenced peak-depth raster.
- `services/persistence.py`: optional PostGIS database and JSONB analysis history.

## Frontend

- `App.jsx` coordinates user input, API calls, error states, exports, and saved history.
- `CatchmentMap.jsx` renders uploaded GeoJSON and DEM watershed boundaries using Leaflet.
- `AnalysisLab.jsx` handles independent model, capacity and depth scenarios. The demo orchestrator in App uses the delineated area for its hydrograph, then copies that peak into the channel check.
- `styles.css` provides responsive dashboard layout and charts.
- Vite proxies `/api` to the local FastAPI service in development. Nginx proxies `/api` to the API container in Compose.

## Persistence

The API creates `analysis_runs` and a descending timestamp index on first history access. Each record stores an analysis type, a JSONB payload, and a server-generated timestamp. This is snapshot history, not a relational hydrology data warehouse. An optional HTTP Basic gate protects the whole API except health. All authenticated requests share one workspace.

## Local runtime

Docker Compose starts PostGIS, FastAPI, and Nginx. Health checks gate API and frontend startup. Host ports bind to loopback by default. For any public deployment, add authentication, HTTPS, managed secrets, rate limiting, access controls, monitoring, and backups first.

## Verification

GitHub Actions runs:
1. Backend unit/API tests against a PostGIS service container.
2. Frontend Vite production build.

The PostGIS integration test saves and reads a snapshot through the API. DEM and hydrograph tests use synthetic data with explicit labels and deterministic assertions.
