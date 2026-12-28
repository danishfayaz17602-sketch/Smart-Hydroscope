# HydroScope
## Intelligent Watershed and Flood Analytics Platform

HydroScope is a geospatial water-resources analytics platform. The platform combines rainfall quality control, event runoff estimation, DEM watershed delineation, event hydrograph generation, rainfall sensitivity scenarios, and saved analysis history through a FastAPI service, React GIS dashboard, and optional PostGIS persistence.

> **Engineering status:** MVP / decision-support prototype. Results are not a substitute for a validated hydrologic or hydraulic study, official flood warning, or professional engineering judgement.

## Try version 0.4

Start the stack with `docker compose up --build`, open [the dashboard](http://localhost:5173) and select **Run full demo**. Save any work first. No uploads or API keys are needed. The samples are synthetic. They exercise the software without representing conditions at the displayed coordinates.

1. Inspect the 48 hourly rainfall intervals, direct runoff and five sensitivity cases. The 69.3 mm example should produce approximately 20.01 mm of direct runoff.
2. Review the DEM boundary and inferred streams. Compare the event peak with the rectangular channel capacity.
3. In **Basin calibration**, inspect the 48 training events and 12 held-out events. Change the separate test storm, select **Fit & evaluate**, then optionally copy that peak into the channel check.
4. In **Surface water depth**, vary the effective rain pulse, select **Map depth**, inspect the cells and download the projected GeoTIFF in metres.
5. Choose **Export analysis** for JSON or **Print / PDF** to save the report. **Save snapshot** requires PostGIS and accepts up to 1 MB. Download saved JSON from **Analysis history**.

These are separate experiments. Only the demo hydrograph and channel check share a peak by default. A model fitted to uploaded event records is specific to that basin. It does not silently change the event calculator or drive the depth raster.

### Experimental API

| Method and path | Inputs | Results |
|---|---|---|
| GET `/api/v1/models/sample.csv` | None | Synthetic event template |
| POST `/api/v1/models/evaluate` | Query `rainfall_mm`, `duration_hr` and optional multipart `file` | Fitted CN, peak estimate, chronological test pairs, MAE, RMSE, NSE, baseline |
| POST `/api/v1/hydraulics/channel` | JSON `width_m`, `depth_m`, `roughness`, `slope`, `peak_m3s` | Bankfull discharge, velocity and capacity margin |
| POST `/api/v1/hydraulics/surface` | Query `excess_mm`, `minutes`, `roughness` and optional DEM | Peak-depth array, GeoTIFF, water balance, watershed and drainage network |

Omitting a file selects the labelled demo. For calibration, use a UTF-8 CSV of at most 1 MB with header `date,rainfall_mm,duration_hr,runoff_mm,peak_m3s`. Supply 20–5,000 independent storms from one site, one per unique ISO date (YYYY-MM-DD). Separate baseflow first. Check storm boundaries, sensor quality and units. Rainfall is in (0, 2000] mm, duration in [0.1, 720] hours, direct runoff in [0, rainfall] mm and peak flow in [0, 1000000] m³/s. Use the event template, which differs from the interval rainfall file.

For the surface endpoint, provide a north-up, projected GeoTIFF in metres with at most 10,000 cells and 1–500 m cell dimensions. Include query parameters `outlet_longitude`, `outlet_latitude` in WGS84 and optionally `snap_distance_cells` (0–10). The dashboard reads these from the GIS panel. The surface pulse accepts 0–500 mm of effective rainfall over 1–60 whole minutes, with Manning's n from 0.01 to 0.3.

See [methods and numerical limits](docs/engineering-methods.md) and [optional operator access](SECURITY.md).

## Implemented capabilities

- Rainfall ingestion, quality control and daily aggregation.
- SCS-CN event runoff depth and runoff-volume calculation.
- DEM conditioning, D8 routing, flow accumulation and pour-point watershed delineation.
- Event direct-runoff hydrograph using cumulative SCS-CN excess rainfall and a tabulated NRCS dimensionless unit hydrograph.
- Deterministic rainfall-depth sensitivity scenarios with peak-discharge and runoff-volume comparison.
- Interactive React dashboard with map, rainfall charts, hydrograph chart, scenario table and JSON export.

## Historical milestone notes

The following capabilities were introduced in earlier milestones:

- SCS Curve Number (SCS-CN) event runoff depth calculation with configurable initial-abstraction ratio.
- Unit-aware runoff-volume calculation from catchment area.
- GeoJSON Polygon and MultiPolygon measurements using the WGS84 ellipsoid.
- Rainfall CSV ingestion with timezone-aware timestamp parsing, non-negative rainfall checks, duplicate rejection, missing-value reporting, interval-gap detection, summary statistics, and daily totals.
- Synthetic rainfall demo endpoint and downloadable sample CSV for testing without external data.
- DEM conditioning, D8 flow direction and accumulation, pour-point snapping, and watershed polygon extraction from GeoTIFF elevation rasters.
- Synthetic terrain demo for repeatable watershed delineation tests without external DEM data.
- React dashboard with Leaflet map, GeoJSON upload, catchment summary, runoff calculator, and JSON result export.
- FastAPI endpoints with request validation and clear modelling assumptions.
- Backend tests and GitHub Actions CI.
- Dockerfiles and Docker Compose for local development.

## Technology

| Layer | Technology |
|---|---|
| Frontend | React, Vite, Leaflet |
| API | Python, FastAPI, Pydantic |
| Geospatial | Shapely, pyproj, Rasterio, NumPy |
| Database | PostgreSQL + PostGIS via psycopg JSONB analysis history |
| Testing | pytest, GitHub Actions |
| Delivery | Docker, Nginx |

## Run with Docker (recommended)

Requirements: Docker Desktop or Docker Engine with the Compose plugin.

From the repository root:

```bash
docker compose up --build
```

Open:
- Dashboard: http://localhost:5173
- API health: http://localhost:8000/api/v1/health
- Interactive API docs: http://localhost:8000/docs

Stop the services:

```bash
docker compose down
```

The API connects to the PostGIS container and stores analysis snapshots as JSONB in an `analysis_runs` table. The table and index are created on first history access. The default database credentials are for local development only; change them before any shared or production deployment.

## Run without Docker

### Requirements
- Python 3.11+
- Node.js 20+

### 1. Start the API

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

### 2. Start the frontend

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` requests to the local API.

## Tests

Backend:

```bash
cd backend
pip install -r requirements.txt
python -m pytest -q
```

Frontend production build:

```bash
cd frontend
npm ci
npm run build
```

The GitHub Actions workflow runs both checks on pushes and pull requests to `main`.

## API endpoints

- `GET /api/v1/health` — API health and version.
- `POST /api/v1/hydrology/scs-cn` — event runoff depth and optional runoff volume.
- `POST /api/v1/gis/area` — geodesic area and perimeter from a GeoJSON Polygon, MultiPolygon, or Feature containing one.
- `POST /api/v1/rainfall/analyse` — multipart CSV upload with required `timestamp` and `rainfall_mm` columns.
- `GET /api/v1/rainfall/demo` — analyse the bundled synthetic two-day dataset.
- `GET /api/v1/rainfall/sample.csv` — download the bundled sample CSV.
- `POST /api/v1/gis/dem/watershed` — multipart GeoTIFF upload with WGS84 outlet coordinates and optional snap distance (query parameters).
- `GET /api/v1/gis/dem/demo` — delineate a watershed from a generated synthetic DEM.
- `POST /api/v1/hydrology/hydrograph` — generate a direct-runoff hydrograph from regularly spaced interval rainfall.
- `POST /api/v1/hydrology/scenarios` — compare rainfall-depth multipliers using the same hydrologic parameters.
- `POST /api/v1/history` — save an analysis snapshot to PostGIS (requires `DATABASE_URL`).
- `GET /api/v1/history?limit=10` — retrieve recent saved snapshots (limit 1–100).

## Hydrology method and units

For event precipitation (P) in mm and dimensionless Curve Number (CN):

[
S = \\frac{25400}{CN} - 254
]

[
I_a = \\lambda S
]

[
Q =
\\begin{cases}
0, & P \\leq I_a \\\\
\\frac{(P-I_a)^2}{P-I_a+S}, & P > I_a
\\end{cases}
]

Here, (S) is potential maximum retention (mm), (I_a) is initial abstraction (mm), and (Q) is event direct-runoff depth (mm). The default initial-abstraction ratio is (lambda=0.2).

When catchment area (A) is supplied in km², runoff volume is:

[
V = Q \\times A \\times 1000
]

where (V) is in m³.

The user must select a Curve Number appropriate to land use, hydrologic soil group, and antecedent moisture conditions. HydroScope does not infer or validate CN automatically.

## Geospatial assumptions and data quality

- GeoJSON coordinates are interpreted as WGS84 longitude/latitude (EPSG:4326), ordered `[longitude, latitude]`.
- Polygon area and perimeter are calculated geodesically on the WGS84 ellipsoid; coordinate degrees are not treated as planar units.
- Polygon holes are subtracted from area and included in perimeter.
- DEM watershed analysis currently accepts single-band GeoTIFF elevation rasters in a projected CRS whose horizontal unit is metres; geographic-degree rasters and non-metre projected units are rejected.
- The DEM processing limit is 50 MB and 500,000 raster cells. D8 flow routing assigns each cell to its steepest downslope neighbour; Priority-Flood fills enclosed depressions.
- Pour-point coordinates are supplied in WGS84 longitude/latitude and transformed into the DEM CRS. The selected outlet is snapped to the maximum-accumulation cell in the configured local search window.
- Check data source, timestamp, spatial resolution, missing values, units, CRS, and licensing before importing rainfall or terrain data.
- Do not treat illustrative boundaries or synthetic data as measured catchments, observed rainfall, or measured discharge.
- Future flood-depth or warning workflows require appropriate hydraulic/hydrologic models, calibration, validation, uncertainty assessment, and qualified review.

## Technical documentation

- [System architecture](docs/architecture.md)
- [Engineering methods and assumptions](docs/engineering-methods.md)
- [Contribution guidelines](CONTRIBUTING.md)
- [Security policy](SECURITY.md)

## Project structure

```text
backend/                  FastAPI API, hydrology/GIS services, tests
docs/                     Architecture and engineering method notes
frontend/                 React dashboard, Leaflet map
.github/workflows/        Continuous integration
docker-compose.yml        Local frontend, API, and PostGIS services
```

## Roadmap

1. MVP 0.1: event runoff calculations and catchment geometry.
2. Rainfall CSV ingestion, quality checks, synthetic demo data, and dashboard summaries (implemented in MVP 0.1).
3. DEM conditioning, D8 flow direction/accumulation, pour-point snapping, and GeoTIFF watershed delineation (implemented in MVP 0.2).
4. Event hydrograph generation with documented unit hydrograph/model assumptions (implemented in MVP 0.3).
5. PostGIS analysis history (implemented in MVP 0.3).
6. Rainfall-depth sensitivity scenarios (implemented in MVP 0.3).
7. Version 0.4 adds event calibration, held-out ML evaluation, drainage mapping, hydraulic screening, printable reports and optional operator access. Field validation and predictive uncertainty assessment require additional site data.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Keep calculations unit-tested, document assumptions and units, and never label an unvalidated estimate as a forecast or warning.


## Rainfall CSV format

Upload a UTF-8 CSV file (maximum 2 MB) containing these required headers:

```csv
timestamp,rainfall_mm
2026-06-01T00:00:00Z,2.4
2026-06-01T01:00:00Z,0.0
2026-06-01T02:00:00Z,1.8
```

Each `rainfall_mm` value must be the accumulated rainfall depth for that observation interval, in millimetres. It must not be an instantaneous intensity. Timestamps must be timezone-aware ISO 8601. Blank rainfall cells are counted as missing and excluded from rainfall totals, but their timestamps remain part of interval and gap checks. Duplicate timestamps, duplicate required headers, extra CSV fields, negative values, non-finite values, invalid timestamps, and datasets over 10,000 non-empty rows are rejected. The service reports the inferred median interval, possible time gaps, irregular intervals, summary statistics, and calendar-day totals. It does not interpolate missing observations or infer rainfall during gaps. The dashboard offers a one-click synthetic demo and a sample CSV download. Synthetic values are illustrative and must not be represented as observed rainfall.



## DEM watershed delineation

Upload a single-band GeoTIFF DEM (`.tif` or `.tiff`) in a projected CRS using metres. Enter a pour point as WGS84 longitude and latitude. The API transforms the point into the DEM CRS, snaps it to a nearby high-flow-accumulation cell, and returns a GeoJSON watershed boundary with area and flow-accumulation summaries.

The current implementation uses Priority-Flood depression filling and D8 steepest-descent routing. It is designed as a transparent, bounded prototype: uploads are limited to 50 MB and 500,000 cells. DEM nodata edges, resolution, vertical accuracy, projection, outlet placement, and conditioning choices can materially affect the delineated basin.

The **Run synthetic DEM demo** control generates a small artificial terrain raster and runs the same processing pipeline. Its output is explicitly labelled synthetic and must not be used as a real watershed boundary. DEM delineation is not a flood forecast; compare results against authoritative topographic data and mapped hydrography before engineering use.



## Hydrograph and scenario workflow

1. Load the synthetic rainfall example or upload a CSV with timezone-aware, regularly spaced interval rainfall depths.
2. Confirm that the rainfall quality panel reports no missing values or time gaps. The hydrograph service rejects irregular timestamps rather than silently filling them.
3. Enter catchment area (km²), a defensible catchment Curve Number, and time of concentration (hours).
4. Generate the direct-runoff hydrograph and rainfall sensitivity table.
5. Export the combined analysis as JSON for reproducibility.

The hydrograph method differences cumulative SCS-CN runoff at each rainfall interval to estimate incremental effective rainfall, then convolves those increments with a tabulated NRCS dimensionless unit hydrograph. Lag is approximated as 0.6 times time of concentration. The model does not include baseflow, channel routing, spatial rainfall variation, reservoir operations, hydraulic backwater, or floodplain inundation.

Rainfall multipliers in the scenario tool are deterministic sensitivity cases. They are not annual exceedance probabilities, return-period storms, climate projections, or official warnings. Do not use this simplified model alone to size structures or issue public safety decisions.

## Runtime and deployment notes

- Analysis snapshots are persisted in PostGIS when the API is configured with `DATABASE_URL`. An optional shared operator password protects the API. History is shared. Keep this build on a trusted machine.
- Map tiles are provided by OpenStreetMap's public tile service. Respect its tile usage policy; use a suitable tile provider for sustained production traffic.
- No public production URL is configured in this repository. Deploy the Compose stack behind HTTPS and a managed secret store before sharing it publicly.
- Replace local development passwords and restrict database/API exposure before any deployment outside a trusted local machine.


## Model scope and future validation

HydroScope fits the model on demand and discards its weights after each call. It has no pre-trained field model, independently verified flood forecast or public warning service. Retain original input files and check the recorded input hashes to reproduce calibration and terrain experiments.

Before engineering use, validate the catchment and rainfall data, check the event model against independent observations and compare simulated depths with surveys and measured inundation. Quantify uncertainty and obtain qualified review.
