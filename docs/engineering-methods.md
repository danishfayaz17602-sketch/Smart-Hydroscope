# Engineering methods and assumptions

## Event runoff: SCS Curve Number

For event rainfall depth P (mm), Curve Number CN, and initial-abstraction ratio lambda:

- Potential maximum retention: S = 25400/CN - 254 (mm).
- Initial abstraction: Ia = lambda S.
- Direct runoff: Q = 0 when P <= Ia; otherwise Q = (P - Ia)^2 / (P - Ia + S).

For area A in km², event runoff volume is V = Q A 1000 (m³). CN and lambda are user inputs; the application does not infer CN from land cover or soil.

## Event hydrograph

Cumulative SCS-CN runoff is evaluated at each rainfall interval. The increase in cumulative runoff is treated as incremental effective rainfall. Each increment is transformed by a tabulated NRCS dimensionless unit hydrograph and superposed in time.

The model assumes:
- Regular, timezone-aware interval rainfall depths.
- One lumped Curve Number for the catchment.
- User-supplied time of concentration.
- Lag time = 0.6 times time of concentration.
- No baseflow, channel routing, spatially varying rainfall, reservoir operations, or backwater.

Rainfall sensitivity scenarios multiply the supplied hyetograph by deterministic factors. These cases are not probability-based design storms or return-period estimates.

## DEM watershed delineation

The DEM workflow:
1. Validates GeoTIFF, projected CRS, metre units, file size, and raster cell count.
2. Applies Priority-Flood depression filling and a small gradient on filled flats.
3. Assigns each valid cell to its steepest downslope D8 neighbour.
4. Computes flow accumulation using a topological queue.
5. Snaps the requested WGS84 pour point to a nearby cell with maximum accumulation.
6. Traces upstream contributors and polygonizes the basin.

Current bounds are 50 MB and 500,000 cells. Results depend on DEM resolution, vertical datum and accuracy, nodata boundaries, depression treatment, and outlet location.

## Geodesic catchment area

GeoJSON polygon and multipolygon coordinates are interpreted as WGS84 longitude/latitude. Area and perimeter are measured on the WGS84 ellipsoid; polygon holes are subtracted from area.

## Validation required before engineering use

- Verify rainfall gauge quality, time zones, units, missing intervals, and representativeness.
- Derive or calibrate CN using land use, hydrologic soil group, and antecedent moisture conditions.
- Estimate time of concentration from documented catchment properties and check against observed response.
- Compare hydrograph peak, timing, and volume with measured discharge where available.
- Validate DEM-derived boundaries against authoritative topographic data and hydrography.
- Record uncertainty and model version with every reported result.

HydroScope does not currently provide a trained ML predictor, calibrated operational basin model, hydraulic solver, flood-depth map, or public warning service. Synthetic data is for software demonstration and tests only.
