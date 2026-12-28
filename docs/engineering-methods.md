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

## Calibration and event prediction

Sort events by date. Use the earliest floor(0.8 × N) events for fitting only. Select the integer CN in [1, 100] minimizing mean squared runoff error using Ia/S = 0.2. The first minimizing CN wins ties. Reject training data with constant rainfall, runoff or peak flow, or no identifiable response. Duration and peak labels are basin-specific.

Form predictors from storm rainfall P, duration T, P/T, fitted direct runoff Q and Q/T. Standardize using training means and standard deviations, leaving constant columns at zero. Solve the centered ridge normal equations with penalty 1 and an unpenalized intercept. Clip estimated peaks at zero. Flag a scenario when a feature falls outside its training range. A scenario uses the storm totals supplied by the operator and is not a forecast of future rainfall.

Score against the remaining events. MAE is the mean absolute residual. RMSE is the square root of the mean squared residual. Both use the target's units. NSE is one minus the ratio of squared residual sum to the reference sum of squares around its mean. It is null for negligible reference variance. The peak baseline uses the training mean. Repeated tuning against the holdout invalidates its interpretation as an unseen test. Retain independent events for final validation.

The bundled generator uses a fixed seed, an SCS-derived response with varying CN, and a duration-dependent synthetic peak. Scores on these data measure software behavior on a related mathematical process and have no evidential value for a real site.

## Channel and drainage checks

For width b and bankfull depth y, area A = by, wetted perimeter = b + 2y and hydraulic radius R = A/(b + 2y). Manning's SI velocity is R^(2/3) × sqrt(slope) / n. Capacity equals A times velocity. Margin equals capacity minus the supplied peak. The calculation assumes a rectangular prismatic reach and steady uniform flow. It does not account for freeboard, structures or backwater.

The D8 network retains links from contributing cells with at least 3% of basin cells upstream, rounded up with a minimum of five. Exclude the outlet's downstream link. Divide total projected link length in km by basin area in km² to obtain drainage density. For display, include vectors only for 1–2,000 links. This area threshold is illustrative. Validate against local hydrography.

## Depth screening

The experimental solver uses a simplified [Manning diffusion-wave approximation](https://www.hec.usace.army.mil/confluence/rasdocs/hecras/latest/technical-reference/hydraulic-equations/diffusive-wave-equation). It is a custom explicit calculation. It has not been benchmarked against HEC-RAS.

1. Use the filled DEM for the D8 mask and the original elevations for surface water. Start dry. Treat the mask boundary as closed and drain the snapped outlet completely at every step.
2. Apply the specified excess uniformly over the pulse and simulate the same duration again without rain. The time step is two seconds.
3. Exchange water across each horizontal and vertical face. For center spacing L and surface level difference ΔH, the donor depth transfer is dt × h^(5/3) × sqrt(|ΔH| / L) / (n × L). Here h is the higher water surface minus the higher bed, floored at zero.
4. Limit each transfer by one quarter of donor depth and one eighth of the absolute head difference. Simultaneous equal-and-opposite transfers conserve water. The solver reports steps on which any face was limited. Frequent limiting biases timing and depth. Balance error is input minus final storage and drainage.
5. Export maximum depth per cell in metres with the original transform and CRS. GeoTIFF nodata is −9999. The browser grid rounds to mm and uses −1 for excluded cells. Area reaching 5 cm uses unrounded depths.

Peaks occur at different times. No momentum, pipes, channel overflow, boundary inflows, downstream stages or explicit infiltration are modeled. Four-face routing can isolate diagonally connected cells in a D8 watershed. Survey datum, vertical units, time-step and grid convergence, outlet assumptions and local calibration require independent checks. The result is unsuitable for emergency response, evacuation, design or hazard zoning.
