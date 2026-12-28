import { useMemo, useState } from "react";
import {
  Activity, ArrowDownToLine, CloudRain, Compass, Droplets, FileJson,
  Gauge, Layers3, MapPinned, RefreshCw, ShieldCheck, Waves,
} from "lucide-react";
import CatchmentMap from "./components/CatchmentMap.jsx";

const SAMPLE_GEOJSON = {
  type: "Feature",
  properties: { name: "Illustrative test boundary — not an actual watershed" },
  geometry: {
    type: "Polygon",
    coordinates: [[
      [74.80, 34.05], [74.82, 34.05], [74.82, 34.07],
      [74.80, 34.07], [74.80, 34.05],
    ]],
  },
};

async function apiPost(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : "Request failed. Check the input and API service.";
    throw new Error(detail);
  }
  return payload;
}


async function apiUpload(path, file) {
  const form = new FormData();
  form.append("file", file);
  const response = await fetch(path, { method: "POST", body: form });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof payload.detail === "string" ? payload.detail : "Rainfall CSV analysis failed.";
    throw new Error(detail);
  }
  return payload;
}

function Metric({ label, value, unit, icon: Icon, accent = "blue" }) {
  return (
    <div className="metric-card">
      <div className={`metric-icon ${accent}`}><Icon size={17} /></div>
      <div className="metric-copy">
        <span>{label}</span><strong>{value}</strong><small>{unit}</small>
      </div>
    </div>
  );
}

export default function App() {
  const [rainfall, setRainfall] = useState("100");
  const [curveNumber, setCurveNumber] = useState("75");
  const [area, setArea] = useState("2");
  const [abstraction, setAbstraction] = useState("0.2");
  const [runoff, setRunoff] = useState(null);
  const [runoffBusy, setRunoffBusy] = useState(false);
  const [geometry, setGeometry] = useState(null);
  const [watershed, setWatershed] = useState(null);
  const [watershedBusy, setWatershedBusy] = useState(false);
  const [watershedResult, setWatershedResult] = useState(null);
  const [outletLongitude, setOutletLongitude] = useState("74.88");
  const [outletLatitude, setOutletLatitude] = useState("34.08");
  const [snapDistance, setSnapDistance] = useState("3");
  const [areaResult, setAreaResult] = useState(null);
  const [mapBusy, setMapBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [rainfallAnalysis, setRainfallAnalysis] = useState(null);
  const [rainfallBusy, setRainfallBusy] = useState(false);
  const [hydrograph, setHydrograph] = useState(null);
  const [scenarios, setScenarios] = useState(null);
  const [hydrographBusy, setHydrographBusy] = useState(false);
  const [timeOfConcentration, setTimeOfConcentration] = useState("3");
  const [history, setHistory] = useState([]);
  const [historyBusy, setHistoryBusy] = useState(false);

  const runoffPercent = useMemo(
    () => runoff ? Math.max(0, Math.min(100, runoff.runoff_fraction * 100)) : 0,
    [runoff],
  );
  const maxDailyRainfall = useMemo(
    () => Math.max(...(rainfallAnalysis?.daily_totals || []).map((day) => day.rainfall_mm), 0.001),
    [rainfallAnalysis],
  );

  async function calculateRunoff(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    setRunoffBusy(true);
    try {
      const payload = {
        rainfall_mm: Number(rainfall),
        curve_number: Number(curveNumber),
        initial_abstraction_ratio: Number(abstraction),
      };
      if (area.trim() !== "") payload.area_km2 = Number(area);
      const result = await apiPost("/api/v1/hydrology/scs-cn", payload);
      setRunoff(result);
      setNotice("Runoff calculation completed.");
    } catch (err) {
      setError(err.message || "Unable to calculate runoff.");
    } finally {
      setRunoffBusy(false);
    }
  }

  async function loadDemoRainfall() {
    setError("");
    setNotice("");
    setRainfallBusy(true);
    try {
      const response = await fetch("/api/v1/rainfall/demo");
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(typeof payload.detail === "string" ? payload.detail : "Unable to load demo rainfall data.");
      }
      setRainfallAnalysis(payload);
      setHydrograph(null);
      setScenarios(null);
      setNotice("Synthetic demo rainfall loaded. This dataset is illustrative, not observed rainfall.");
    } catch (err) {
      setError(err.message || "Unable to load demo rainfall data.");
    } finally {
      setRainfallBusy(false);
    }
  }

  async function analyseRainfallFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError("");
    setNotice("");
    setRainfallBusy(true);
    try {
      if (file.size > 2 * 1024 * 1024) {
        throw new Error("Rainfall CSV must be 2 MB or smaller.");
      }
      const result = await apiUpload("/api/v1/rainfall/analyse", file);
      setRainfallAnalysis(result);
      setHydrograph(null);
      setScenarios(null);
      setNotice("Rainfall CSV analysed. Review the quality checks before using these observations in a model.");
    } catch (err) {
      setError(err.message || "Unable to analyse rainfall CSV.");
    } finally {
      setRainfallBusy(false);
      event.target.value = "";
    }
  }

  async function generateHydrologyProducts() {
    if (!rainfallAnalysis?.series?.length) {
      setError("Load or upload rainfall data before generating a hydrograph.");
      return;
    }
    if (rainfallAnalysis.missing_rainfall_rows || rainfallAnalysis.gap_count || rainfallAnalysis.irregular_interval_count) {
      setError("Hydrograph generation requires complete, regularly spaced rainfall observations. Resolve missing values and time gaps first.");
      return;
    }
    setError("");
    setNotice("");
    setHydrographBusy(true);
    try {
      const payload = {
        rainfall_series: rainfallAnalysis.series,
        area_km2: Number(area),
        curve_number: Number(curveNumber),
        time_of_concentration_hr: Number(timeOfConcentration),
        initial_abstraction_ratio: Number(abstraction),
      };
      const [hydrographResult, scenarioResult] = await Promise.all([
        apiPost("/api/v1/hydrology/hydrograph", payload),
        apiPost("/api/v1/hydrology/scenarios", payload),
      ]);
      setHydrograph(hydrographResult);
      setScenarios(scenarioResult);
      setNotice("Event hydrograph and rainfall sensitivity scenarios generated.");
    } catch (err) {
      setError(err.message || "Unable to generate hydrology products. Check rainfall intervals and model inputs.");
    } finally {
      setHydrographBusy(false);
    }
  }

  async function loadDemoWatershed() {
    setError("");
    setNotice("");
    setWatershedBusy(true);
    try {
      const response = await fetch("/api/v1/gis/dem/demo");
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "DEM demo analysis failed.");
      setWatershed(payload.geometry);
      setWatershedResult(payload);
      setNotice("Synthetic DEM watershed delineated. This is illustrative terrain, not a surveyed watershed.");
    } catch (err) {
      setError(err.message || "Unable to run DEM demo.");
    } finally {
      setWatershedBusy(false);
    }
  }

  async function analyseDemFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError("");
    setNotice("");
    setWatershedBusy(true);
    try {
      if (file.size > 50 * 1024 * 1024) throw new Error("DEM GeoTIFF must be 50 MB or smaller.");
      const form = new FormData();
      form.append("file", file);
      const query = new URLSearchParams({
        outlet_longitude: outletLongitude,
        outlet_latitude: outletLatitude,
        snap_distance_cells: snapDistance,
      });
      const response = await fetch(`/api/v1/gis/dem/watershed?${query}`, { method: "POST", body: form });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "DEM watershed analysis failed.");
      setWatershed(payload.geometry);
      setWatershedResult(payload);
      setNotice("DEM watershed delineation completed. Review the raster resolution and outlet assumptions.");
    } catch (err) {
      setError(err.message || "Unable to analyse DEM.");
    } finally {
      setWatershedBusy(false);
      event.target.value = "";
    }
  }

  async function loadGeometry(geojson) {
    setError("");
    setNotice("");
    setMapBusy(true);
    try {
      const result = await apiPost("/api/v1/gis/area", { geojson });
      setGeometry(geojson);
      setAreaResult(result);
      setArea(result.area_km2.toFixed(6));
      setNotice("Catchment geometry analysed successfully. The measured area has been copied to the runoff calculator.");
    } catch (err) {
      setError(err.message || "Unable to analyse this GeoJSON.");
    } finally {
      setMapBusy(false);
    }
  }

  async function handleFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      if (file.size > 10 * 1024 * 1024) throw new Error("GeoJSON file must be 10 MB or smaller.");
      const parsed = JSON.parse(await file.text());
      await loadGeometry(parsed);
    } catch (err) {
      setError(err instanceof SyntaxError ? "The selected file is not valid JSON." : err.message);
    }
    event.target.value = "";
  }

  async function saveAnalysisHistory() {
    const payload = {
      generated_at: new Date().toISOString(),
      rainfall_analysis: rainfallAnalysis,
      runoff_analysis: runoff,
      catchment_analysis: areaResult,
      watershed_analysis: watershedResult,
      hydrograph_analysis: hydrograph,
      rainfall_scenarios: scenarios,
    };
    if (!Object.values(payload).some((value) => value != null)) {
      setError("There is no analysis to save yet.");
      return;
    }
    setHistoryBusy(true);
    setError("");
    setNotice("");
    try {
      await apiPost("/api/v1/history", { analysis_type: "combined", payload });
      const response = await fetch("/api/v1/history?limit=10");
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Unable to refresh saved analysis history.");
      setHistory(result.items || []);
      setNotice("Analysis snapshot saved to the configured PostGIS database.");
    } catch (err) {
      setError(err.message || "Unable to save analysis history.");
    } finally {
      setHistoryBusy(false);
    }
  }

  async function loadAnalysisHistory() {
    setHistoryBusy(true);
    setError("");
    try {
      const response = await fetch("/api/v1/history?limit=10");
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || "Unable to load analysis history.");
      setHistory(result.items || []);
      setNotice(`Loaded ${result.count || 0} saved analysis snapshots.`);
    } catch (err) {
      setError(err.message || "Unable to load analysis history.");
    } finally {
      setHistoryBusy(false);
    }
  }

  function exportResults() {
    if (!runoff && !areaResult && !rainfallAnalysis && !watershedResult) return;
    const report = {
      generated_at: new Date().toISOString(),
      platform: "HydroScope MVP 0.3.0",
      status: "Decision-support estimate; not a validated flood forecast.",
      runoff_analysis: runoff,
      catchment_analysis: areaResult,
      watershed_analysis: watershedResult,
      rainfall_analysis: rainfallAnalysis,
      hydrograph_analysis: hydrograph,
      rainfall_scenarios: scenarios,
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "hydroscope-analysis.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Waves size={23} /></div>
          <div><strong>HydroScope</strong><span>WATERSHED INTELLIGENCE</span></div>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <a className="nav-item active" href="#overview"><Activity size={17} /> Overview</a>
        <a className="nav-item" href="#rainfall-section"><CloudRain size={17} /> Rainfall & runoff</a>
        <a className="nav-item" href="#gis-section"><Layers3 size={17} /> Catchment GIS</a>
        <a className="nav-item" href="#scenario-results"><Gauge size={17} /> Rainfall scenarios</a>
        <div className="sidebar-bottom">
          <div className="api-status"><span className="status-dot" /> Local analysis workspace</div>
          <div className="version-label">HYDROSCOPE · MVP 0.3.0</div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <b>Overview</b></div>
          <div className="topbar-right">
            <span className="environment"><span /> DEVELOPMENT</span><span className="avatar">HS</span>
          </div>
        </header>

        <section className="page-heading" id="overview">
          <div>
            <div className="eyebrow"><Compass size={14} /> HYDROLOGIC ANALYSIS WORKSPACE</div>
            <h1>Watershed overview</h1>
            <p>Process rainfall observations, delineate catchments, generate event hydrographs and compare rainfall sensitivity scenarios.</p>
          </div>
          <div className="heading-actions">
            <button className="text-button" type="button" onClick={loadAnalysisHistory} disabled={historyBusy}>{historyBusy ? "Loading…" : "Analysis history"}</button>
            <button className="text-button" type="button" onClick={saveAnalysisHistory} disabled={historyBusy || (!runoff && !areaResult && !rainfallAnalysis && !watershedResult && !hydrograph && !scenarios)}>{historyBusy ? "Saving…" : "Save snapshot"}</button>
            <button className="export-button" onClick={exportResults} disabled={!runoff && !areaResult && !rainfallAnalysis && !watershedResult && !hydrograph && !scenarios}>
              <ArrowDownToLine size={16} /> Export analysis
            </button>
          </div>
        </section>

        {history.length > 0 && (
          <section className="history-strip">
            <div><b>Saved analysis history</b><span>{history.length} most recent snapshots</span></div>
            {history.slice(0, 5).map((item) => (
              <div className="history-item" key={item.id}>
                <span>#{item.id} · {item.analysis_type}</span>
                <time>{new Date(item.created_at).toLocaleString()}</time>
              </div>
            ))}
          </section>
        )}

        {(error || notice) && (
          <div className={error ? "alert error-alert" : "alert success-alert"}>
            <span>{error || notice}</span>
            <button onClick={() => { setError(""); setNotice(""); }} aria-label="Dismiss">×</button>
          </div>
        )}

        <section className="metrics-grid">
          <Metric label="EVENT RAINFALL" value={rainfallAnalysis ? rainfallAnalysis.total_rainfall_mm.toFixed(1) : runoff ? runoff.rainfall_mm.toFixed(1) : "—"} unit="millimetres" icon={CloudRain} accent="cyan" />
          <Metric label="DIRECT RUNOFF" value={runoff ? runoff.runoff_mm.toFixed(2) : "—"} unit="millimetres" icon={Droplets} accent="teal" />
          <Metric label="PEAK DISCHARGE" value={hydrograph ? hydrograph.peak_discharge_m3s.toFixed(2) : "—"} unit="cubic metres / second" icon={Gauge} accent="violet" />
          <Metric label="CATCHMENT AREA" value={watershedResult ? watershedResult.area_km2.toFixed(3) : areaResult ? areaResult.area_km2.toFixed(3) : "—"} unit="square kilometres" icon={MapPinned} accent="amber" />
        </section>


        <section className="panel rainfall-panel" id="rainfall-section">
          <div className="panel-heading">
            <div><div className="panel-kicker">RAINFALL DATA ENGINE</div><h2>Rainfall time-series analysis</h2></div>
            <div className="rainfall-actions">
              <button className="text-button" type="button" onClick={loadDemoRainfall} disabled={rainfallBusy}>
                {rainfallBusy ? "Loading…" : "Load demo data"}
              </button>
              <a className="text-button sample-download" href="/api/v1/rainfall/sample.csv" download>
                Download sample CSV
              </a>
              <label className="upload-button">
                <FileJson size={15} /> {rainfallBusy ? "Analysing…" : "Upload rainfall CSV"}
                <input type="file" accept=".csv,text/csv" onChange={analyseRainfallFile} hidden disabled={rainfallBusy} />
              </label>
            </div>
          </div>
          <p className="panel-description">
            Import interval rainfall observations, inspect data quality, identify time gaps, and review daily totals.
            Required CSV headers: <code>timestamp,rainfall_mm</code>.
          </p>
          <div className="rainfall-format">
            <span>2026-06-01T00:00:00Z, 2.4</span>
            <span>2026-06-01T01:00:00Z, 0.0</span>
            <span>2026-06-01T02:00:00Z, 1.8</span>
          </div>
          {rainfallAnalysis ? (
            <>
              {rainfallAnalysis.dataset_label && (
                <div className="dataset-label"><ShieldCheck size={13} /> {rainfallAnalysis.dataset_label}</div>
              )}
              <div className="rainfall-stats">
                <div><span>VALID OBSERVATIONS</span><b>{rainfallAnalysis.observation_count.toLocaleString("en-IN")}</b></div>
                <div><span>TOTAL RECORDED RAIN</span><b>{rainfallAnalysis.total_rainfall_mm.toFixed(2)} mm</b></div>
                <div><span>MAX INTERVAL</span><b>{rainfallAnalysis.maximum_interval_rainfall_mm.toFixed(2)} mm</b></div>
                <div><span>INFERRED INTERVAL</span><b>{rainfallAnalysis.inferred_interval_minutes == null ? "—" : `${rainfallAnalysis.inferred_interval_minutes} min`}</b></div>
              </div>
              <div className="quality-strip">
                <span>Quality review</span>
                <b>{rainfallAnalysis.missing_rainfall_rows} missing values</b>
                <b>{rainfallAnalysis.gap_count} detected gaps</b>
                <b>{rainfallAnalysis.irregular_interval_count} irregular intervals</b>
              </div>
              <div className="rainfall-chart" aria-label="Daily rainfall totals">
                {rainfallAnalysis.daily_totals.slice(0, 14).map((item) => (
                  <div className="rainfall-bar-column" key={item.date}>
                    <b>{item.rainfall_mm.toFixed(1)} mm</b>
                    <div className="rainfall-bar-track">
                      <div className="rainfall-bar" style={{ height: `${Math.max(3, item.rainfall_mm / maxDailyRainfall * 100)}%` }} />
                    </div>
                    <span>{item.date}</span>
                  </div>
                ))}
              </div>
              <div className="rainfall-table-wrap">
                <table className="rainfall-table">
                  <thead><tr><th>DATE</th><th>DAILY RAINFALL</th></tr></thead>
                  <tbody>
                    {rainfallAnalysis.daily_totals.slice(0, 10).map((item) => (
                      <tr key={item.date}><td>{item.date}</td><td>{item.rainfall_mm.toFixed(2)} mm</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="small-note">
                {rainfallAnalysis.start_timestamp} to {rainfallAnalysis.end_timestamp}.
                Blank values are excluded; missing periods are not assumed to have zero rainfall.
              </p>
            </>
          ) : (
            <div className="rainfall-empty">No rainfall dataset loaded. Upload a CSV to generate the time-series summary and quality report.</div>
          )}
          <div className="hydrograph-controls">
            <label>Catchment area (km²) <input type="number" min="0.001" step="any" value={area} onChange={(event) => setArea(event.target.value)} /></label>
            <label>Curve Number <input type="number" min="1" max="100" step="any" value={curveNumber} onChange={(event) => setCurveNumber(event.target.value)} /></label>
            <label>Time of concentration (h) <input type="number" min="0.01" max="720" step="any" value={timeOfConcentration} onChange={(event) => setTimeOfConcentration(event.target.value)} /></label>
            <button className="text-button" type="button" onClick={generateHydrologyProducts} disabled={hydrographBusy || !rainfallAnalysis}>
              {hydrographBusy ? "Calculating…" : "Generate hydrograph & scenarios"}
            </button>
          </div>
          {hydrograph && (
            <div className="hydrograph-results">
              <div className="hydrograph-heading"><div><div className="panel-kicker">EVENT RESPONSE</div><h3>Direct-runoff hydrograph</h3></div><span>m³/s</span></div>
              <div className="hydrograph-metrics">
                <div><span>PEAK DISCHARGE</span><b>{hydrograph.peak_discharge_m3s.toFixed(3)} m³/s</b></div>
                <div><span>RUNOFF VOLUME</span><b>{hydrograph.runoff_volume_m3.toLocaleString("en-IN", { maximumFractionDigits: 0 })} m³</b></div>
                <div><span>EFFECTIVE RAINFALL</span><b>{hydrograph.effective_rainfall_mm.toFixed(2)} mm</b></div>
                <div><span>TIME TO PEAK</span><b>{hydrograph.time_to_peak_from_start_hr.toFixed(2)} h</b></div>
              </div>
              <div className="hydrograph-chart" aria-label="Direct runoff discharge over time">
                {hydrograph.series.filter((_, index) => index % Math.max(1, Math.ceil(hydrograph.series.length / 80)) === 0).map((point) => (
                  <div className="hydrograph-point" key={point.time_hr} title={`${point.time_hr.toFixed(2)} h: ${point.discharge_m3s.toFixed(3)} m³/s`}>
                    <div style={{ height: `${Math.max(1, point.discharge_m3s / Math.max(hydrograph.peak_discharge_m3s, 0.001) * 100)}%` }} />
                  </div>
                ))}
              </div>
              <p className="small-note">{hydrograph.method}. Lag time = 0.6 Tc. This lumped event estimate excludes baseflow and channel routing.</p>
            </div>
          )}
          {scenarios && (
            <div className="scenario-results" id="scenario-results">
              <div className="hydrograph-heading"><div><div className="panel-kicker">SENSITIVITY ANALYSIS</div><h3>Rainfall scenario comparison</h3></div></div>
              <div className="rainfall-table-wrap">
                <table className="rainfall-table">
                  <thead><tr><th>SCENARIO</th><th>RAIN (mm)</th><th>PEAK (m³/s)</th><th>VOLUME (m³)</th></tr></thead>
                  <tbody>{scenarios.scenarios.map((item) => (
                    <tr key={item.rainfall_multiplier}><td>{item.label}</td><td>{item.total_rainfall_mm.toFixed(1)}</td><td>{item.peak_discharge_m3s.toFixed(3)}</td><td>{item.runoff_volume_m3.toLocaleString("en-IN", { maximumFractionDigits: 0 })}</td></tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="small-note">{scenarios.warning}</p>
            </div>
          )}
        </section>

        <section className="analysis-grid" id="gis-section">
          <div className="panel runoff-panel">
            <div className="panel-heading">
              <div><div className="panel-kicker">HYDROLOGY ENGINE</div><h2>Event runoff calculator</h2></div>
              <span className="method-chip">SCS · CN METHOD</span>
            </div>
            <p className="panel-description">Estimate direct-runoff depth from an event rainfall total and a user-selected Curve Number.</p>
            <form onSubmit={calculateRunoff}>
              <div className="form-grid">
                <label>Rainfall depth <span>mm</span>
                  <input type="number" min="0" max="2000" step="0.1" value={rainfall} onChange={(e) => setRainfall(e.target.value)} required />
                </label>
                <label>Curve Number <span>CN</span>
                  <input type="number" min="1" max="100" step="0.1" value={curveNumber} onChange={(e) => setCurveNumber(e.target.value)} required />
                </label>
                <label>Catchment area <span>km² · optional</span>
                  <input type="number" min="0.000001" step="any" value={area} onChange={(e) => setArea(e.target.value)} placeholder="e.g. 2.5" />
                </label>
                <label>Initial abstraction ratio <span>Ia / S</span>
                  <select value={abstraction} onChange={(e) => setAbstraction(e.target.value)}>
                    <option value="0.2">0.20 · conventional assumption</option>
                    <option value="0.05">0.05 · alternative assumption</option>
                    <option value="0.1">0.10</option>
                  </select>
                </label>
              </div>
              <div className="form-footnote"><ShieldCheck size={14} /> CN must be selected from suitable soil and land-use conditions.</div>
              <button className="primary-button" type="submit" disabled={runoffBusy}>
                {runoffBusy ? <RefreshCw className="spin" size={16} /> : <Activity size={16} />}
                {runoffBusy ? "Calculating…" : "Calculate event runoff"}
              </button>
            </form>

            {runoff && (
              <div className="result-block">
                <div className="result-head"><span>CALCULATION RESULT</span><b>{runoff.runoff_mm.toFixed(2)} mm runoff</b></div>
                <div className="runoff-track"><div style={{ width: `${runoffPercent}%` }} /></div>
                <div className="track-labels"><span>0% rainfall</span><span>{runoffPercent.toFixed(1)}% converted to runoff</span></div>
                <div className="result-facts">
                  <div><span>Potential retention (S)</span><b>{runoff.potential_retention_mm.toFixed(2)} mm</b></div>
                  <div><span>Initial abstraction (Ia)</span><b>{runoff.initial_abstraction_mm.toFixed(2)} mm</b></div>
                  {runoff.runoff_volume_m3 != null && <div><span>Estimated runoff volume</span><b>{runoff.runoff_volume_m3.toLocaleString("en-IN", { maximumFractionDigits: 1 })} m³</b></div>}
                </div>
                <p className="result-caveat">Event runoff estimate only. This does not calculate peak discharge, flood depth, or timing.</p>
              </div>
            )}
          </div>

          <div className="panel map-panel">
            <div className="panel-heading">
              <div><div className="panel-kicker">GEOSPATIAL WORKSPACE</div><h2>Catchment boundary</h2></div>
              <span className="live-chip"><span /> MAP VIEW</span>
            </div>
            <div className="map-toolbar">
              <div><MapPinned size={15} /><span>{areaResult ? areaResult.geometry_type : "No boundary loaded"}</span></div>
              <label className="upload-button">
                <FileJson size={15} /> Import GeoJSON
                <input type="file" accept=".json,.geojson,application/geo+json,application/json" onChange={handleFile} hidden />
              </label>
            </div>
            <CatchmentMap geometry={geometry?.type === "Feature" ? geometry.geometry : geometry} watershed={watershed} />
            <div className="map-footer">
              <span>{watershedBusy ? "Processing DEM…" : watershed ? "DEM-derived watershed displayed" : mapBusy ? "Analysing geometry…" : areaResult ? "WGS84 geodesic measurement" : "Awaiting boundary or DEM"}</span>
              <button className="text-button" onClick={() => loadGeometry(SAMPLE_GEOJSON)} disabled={mapBusy}>Load sample boundary</button>
            </div>
            <div className="dem-inputs">
              <label>Outlet longitude <input type="number" min="-180" max="180" step="any" value={outletLongitude} onChange={(event) => setOutletLongitude(event.target.value)} /></label>
              <label>Outlet latitude <input type="number" min="-90" max="90" step="any" value={outletLatitude} onChange={(event) => setOutletLatitude(event.target.value)} /></label>
              <label>Snap radius <input type="number" min="0" max="10" step="1" value={snapDistance} onChange={(event) => setSnapDistance(event.target.value)} /></label>
            </div>
            <div className="dem-actions">
              <button className="text-button" type="button" onClick={loadDemoWatershed} disabled={watershedBusy}>
                {watershedBusy ? "Processing…" : "Run synthetic DEM demo"}
              </button>
              <label className="upload-button">
                <FileJson size={14} /> Upload DEM GeoTIFF
                <input type="file" accept=".tif,.tiff,image/tiff" onChange={analyseDemFile} hidden disabled={watershedBusy} />
              </label>
            </div>
            {watershedResult && (
              <div className="dem-summary">
                {watershedResult.dataset_label && <div className="dataset-label"><ShieldCheck size={13} /> {watershedResult.dataset_label}</div>}
                <div><span>DELINEATED AREA</span><b>{watershedResult.area_km2.toFixed(3)} km²</b></div>
                <div><span>CONTRIBUTING CELLS</span><b>{watershedResult.watershed_cells.toLocaleString("en-IN")}</b></div>
                <div><span>OUTLET ACCUMULATION</span><b>{watershedResult.outlet_flow_accumulation_cells.toLocaleString("en-IN")} cells</b></div>
                <p className="small-note">D8 flow routing · {watershedResult.cell_area_m2.toFixed(0)} m² cells · snapped outlet {watershedResult.snap_distance_cells.toFixed(1)} cells from requested point.</p>
              </div>
            )}
            {areaResult && (
              <div className="area-summary">
                <div><span>AREA</span><b>{areaResult.area_km2.toFixed(4)} km²</b></div>
                <div><span>HECTARES</span><b>{areaResult.area_hectares.toFixed(2)} ha</b></div>
                <div><span>PERIMETER</span><b>{areaResult.perimeter_km.toFixed(2)} km</b></div>
              </div>
            )}
          </div>
        </section>

        <section className="bottom-grid">
          <div className="panel method-panel">
            <div className="panel-heading"><div><div className="panel-kicker">MODEL TRANSPARENCY</div><h2>How the estimate works</h2></div></div>
            <div className="equation-card">
              <div><span>Potential retention</span><code>S = 25400 / CN − 254</code></div>
              <div><span>Initial abstraction</span><code>Ia = λ × S</code></div>
              <div><span>Direct runoff</span><code>Q = (P − Ia)² / (P − Ia + S)</code></div>
            </div>
            <p className="small-note">All depths are in millimetres. Runoff volume = Q × area × 1,000 when area is in km². The default λ is 0.2.</p>
          </div>
          <div className="panel roadmap-panel">
            <div className="panel-heading"><div><div className="panel-kicker">PRODUCT ROADMAP</div><h2>Analysis modules</h2></div></div>
            <div className="roadmap-row complete"><span className="roadmap-check">✓</span><div><b>Runoff & catchment geometry</b><small>Available in MVP</small></div><span className="state-label">ACTIVE</span></div>
            <div className="roadmap-row"><span className="roadmap-number">02</span><div><b>Rainfall data processing</b><small>CSV import, quality checks, time series</small></div><span className="state-label planned">NEXT</span></div>
            <div className="roadmap-row"><span className="roadmap-number">03</span><div><b>Terrain & drainage analysis</b><small>DEM, flow direction, accumulation</small></div><span className="state-label planned">PLANNED</span></div>
            <div className="roadmap-row"><span className="roadmap-number">04</span><div><b>Hydrographs & flood scenarios</b><small>Model selection, calibration, validation</small></div><span className="state-label planned">PLANNED</span></div>
          </div>
        </section>

        <footer className="app-footer">
          <span>HydroScope <b>·</b> An engineering decision-support prototype</span>
          <span><ShieldCheck size={13} /> Not an official flood warning system</span>
        </footer>
      </main>
    </div>
  );
}
