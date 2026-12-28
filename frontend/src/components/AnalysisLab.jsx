import { useState, useEffect, useRef } from "react";
import { ArrowDownToLine, FlaskConical, Waves } from "lucide-react";

const fmt = (value, places = 2) => value == null ? "—" : value.toFixed(places);

export async function experiment(path, values, file = null) {
  const body = new FormData();
  if (file) body.append("file", file);
  const response = await fetch("/api/v1/" + path + "?" + new URLSearchParams(values), {
    method: "POST", body,
  });
  const result = await response.json();
  if (!response.ok) {
    const detail = result.detail;
    throw new Error(typeof detail === "string" ? detail :
      detail?.[0]?.loc?.at(-1) + " · " + detail?.[0]?.msg);
  }
  return result;
}

function NumberField({ name, label, value, min, max, step = "any" }) {
  return <label>{label}
    <input type="number" required name={name} min={min} max={max} step={step} defaultValue={value} />
  </label>;
}

function RunForm({ submit, reset, title, children }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError("");
    setBusy(true);
    try { await submit(data); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <form onSubmit={run} onChange={() => { reset(); setError(""); }}>
    <fieldset disabled={busy} className="lab-fields">{children}
      <button className="lab-button">{busy ? "Running…" : title}</button>
    </fieldset>
    {error && <div className="alert error-alert" role="alert">{error}</div>}
  </form>;
}

function Scores({ model }) {
  const { scenario, validation } = model;
  const max = Math.max(0.01, ...validation.flatMap(v => [v.measured_peak_m3s, v.estimated_peak_m3s]));
  const line = key => validation.map((v, i) =>
    (i * 600 / (validation.length - 1)) + "," + (114 - v[key] * 105 / max)).join(" ");
  return <div className="model-output">
    <div className="dataset-label">{model.dataset_label} · {model.training_count} training events through {model.training_end} · {model.test_count} held out</div>
    <div className="rainfall-stats">
      <div><span>FITTED CN</span><b>{model.curve_number}</b></div>
      <div><span>TEST STORM</span><b>{scenario.rainfall_mm} mm / {scenario.duration_hr} h</b></div>
      <div><span>RUNOFF</span><b>{fmt(scenario.runoff_mm)} mm</b></div>
      <div><span>ESTIMATED PEAK</span><b>{fmt(scenario.peak_m3s, 3)} m³/s</b></div>
    </div>
    {scenario.extrapolated && <p className="dataset-label">Outside the training range. Treat this estimate as extrapolation.</p>}
    <div className="score-grid">
      <div className="comparison">
        <div><b>Held-out peaks · m³/s</b><span>● Reference</span><span>● Estimated</span></div>
        <svg viewBox="0 0 600 120" role="img" aria-label="Held-out peak flow by event in chronological order">
          {[9, 44, 79, 114].map(y => <path key={y} d={'M0 ' + y + 'h600'} stroke="#36526a" />)}
          {["measured_peak_m3s", "estimated_peak_m3s"].map((key, i) =>
            <polyline key={key} fill="none" stroke={i ? "#eab76d" : "#62d9ca"} strokeWidth="2.5" points={line(key)} />)}
        </svg>
        <div><span>{validation[0].date}</span><span>0 – {fmt(max)} m³/s</span><span>{validation.at(-1).date}</span></div>
      </div>
      <div className="rainfall-table-wrap">
        <table className="rainfall-table"><thead><tr><th>HOLDOUT</th><th>MAE</th><th>RMSE</th><th>NSE</th></tr></thead>
          <tbody>{[["Curve Number · mm", model.runoff_mm], ["Ridge · m³/s", model.peak_m3s], ["Training mean · m³/s", model.baseline_peak_m3s]].map(([label, row]) =>
            <tr key={label}><td>{label}</td><td>{fmt(row.mae, 3)}</td><td>{fmt(row.rmse, 3)}</td><td>{fmt(row.nse, 3)}</td></tr>)}</tbody>
        </table>
        <p className="small-note">Lower errors are better. NSE is undefined for a constant reference.</p>
      </div>
    </div>
    <p className="small-note">{model.warning} This fit is separate from the event calculator.</p>
  </div>;
}

const bands = [[0, "#23415b", "Dry"], [1, "#96ede2", "<5 cm"], [50, "#46c9dc", "5–15 cm"],
  [150, "#3085dc", "15–50 cm"], [500, "#605ad9", "50–100 cm"], [1000, "#e29cef", "≥1 m"]];

function DepthMap({ terrain }) {
  const { surface, snapped_outlet: outlet } = terrain;
  const { peak_mm: grid, balance } = surface;
  const canvas = useRef(null);
  const [hover, setHover] = useState("");
  useEffect(() => {
    const context = canvas.current.getContext("2d");
    grid.forEach((row, y) => row.forEach((value, x) => {
      context.fillStyle = value < 0 ? "#0b1826" : bands.filter(([level]) => level <= value).at(-1)[1];
      context.fillRect(x, y, 1, 1);
    }));
  }, [grid]);
  function inspect(event) {
    const rect = event.currentTarget.getBoundingClientRect();
    const col = Math.floor(grid[0].length * (event.clientX - rect.left) / rect.width);
    const row = Math.floor(grid.length * (event.clientY - rect.top) / rect.height);
    const value = grid[row]?.[col];
    setHover(value >= 0 ? "Row " + (row + 1) + " · Column " + (col + 1) + " · " + value + " mm" : "Outside basin");
  }
  return <div className="depth-result">
    <div className="depth-plot">
      <div className="north">N ↑</div>
      <canvas ref={canvas} width={grid[0].length} height={grid.length} onPointerMove={inspect}
        onPointerLeave={() => setHover("")} aria-label="North-up simulated peak water depth"
        style={{
          aspectRatio: grid[0].length * surface.cell_width_m / (grid.length * surface.cell_height_m),
          maxWidth: (330 * grid[0].length * surface.cell_width_m / (grid.length * surface.cell_height_m)) + "px",
        }} />
      <div>{hover || "Move across the map to inspect depth"}</div>
    </div>
    <div>
      <div className="dataset-label">{terrain.dataset_label} · {fmt(terrain.area_km2, 3)} km²</div>
      <div className="legend">{bands.map(([, color, label]) => <span key={label}><i style={{ background: color }} />{label}</span>)}</div>
      <div className="result-facts">
        <div><span>Maximum depth</span><b>{fmt(surface.maximum_depth_m, 3)} m</b></div>
        <div><span>Area reaching 5 cm</span><b>{fmt(surface.area_above_5cm_m2 / 10000)} ha</b></div>
        <div><span>Input / drained / stored (m³)</span><b>{[balance.input_m3, balance.drained_m3, balance.stored_m3].map(n => fmt(n, 1)).join(" / ")}</b></div>
        <div><span>Balance error</span><b>{Math.abs(balance.balance_error_m3).toExponential(2)} m³</b></div>
        <div><span>Flux-limited steps</span><b>{balance.limited_steps} / {balance.steps}</b></div>
      </div>
      <p className="small-note">Drain at {fmt(outlet.latitude, 5)}, {fmt(outlet.longitude, 5)}. {surface.warning} Frequent limiting can distort the timing and depth.</p>
      <a download="hydroscope-peak-depth-m.tif" className="export-button" href={"data:image/tiff;base64," + surface.geotiff_base64}>
        <ArrowDownToLine size={15} /> Download depth GeoTIFF
      </a>
    </div>
  </div>;
}

export default function AnalysisLab({ results, setResults, hydrograph, apiPost, outlet }) {
  const { model, terrain, channel } = results;
  const update = (key, value) => setResults(previous => ({ ...previous, [key]: value }));
  const [events, setEvents] = useState(null);
  const [dem, setDem] = useState(null);
  const [peak, setPeak] = useState(channel?.inputs.peak_m3s ?? 10);
  return <div id="model-lab">
    <section className="panel lab">
      <div className="panel-heading"><div><div className="panel-kicker">BASIN CALIBRATION</div>
        <h2>Runoff & peak-flow prediction</h2></div><FlaskConical size={19} /></div>
      <p className="panel-description">Fit a Curve Number and a ridge regression for one basin. The latest 20% of storms are held back for evaluation. Enter a separate storm to estimate its response.</p>
      <div className="source-picker">
        <label className="upload-button">Choose event CSV<input hidden type="file" accept=".csv" onChange={e => {
          setEvents(e.target.files[0]); update("model", null); e.target.value = "";
        }} /></label>
        <span>{events?.name || "Synthetic events · 60 storms"}</span>
        {events && <button className="text-button" onClick={() => { setEvents(null); update("model", null); }}>Use demo</button>}
        <a href="/api/v1/models/sample.csv" download>Download example</a>
      </div>
      <p className="small-note">20–5,000 events · date,rainfall_mm,duration_hr,runoff_mm,peak_m3s · use direct runoff with baseflow removed.</p>
      <RunForm title="Fit & evaluate" reset={() => update("model", null)}
        submit={async values => update("model", await experiment("models/evaluate", values, events))}>
        <NumberField label="Storm depth (mm)" name="rainfall_mm" value={model?.scenario.rainfall_mm ?? 85} min="0.01" max="2000" />
        <NumberField label="Storm duration (h)" name="duration_hr" value={model?.scenario.duration_hr ?? 8} min="0.1" max="720" />
      </RunForm>
      {model && <Scores model={model} />}
    </section>
    <section className="panel lab" id="channel">
      <div className="panel-kicker">OPEN CHANNEL HYDRAULICS</div><h2>Rectangular channel capacity</h2>
      <p className="panel-description">Compare a peak flow with Manning’s bankfull discharge. Slope is the drop per metre of channel length.</p>
      <div className="source-picker">
        {hydrograph && <button className="text-button" onClick={() => { setPeak(hydrograph.peak_discharge_m3s.toFixed(5)); update("channel", null); }}>Copy hydrograph peak</button>}
        {model && <button className="text-button" onClick={() => { setPeak(model.scenario.peak_m3s.toFixed(5)); update("channel", null); }}>Copy model peak</button>}
      </div>
      <RunForm title="Check capacity" reset={() => update("channel", null)}
        submit={async values => update("channel", await apiPost("/api/v1/hydraulics/channel", values))}>
        <NumberField label="Width (m)" name="width_m" min=".01" max="10000" value={4} />
        <NumberField label="Depth (m)" name="depth_m" min=".01" max="100" value={1.2} />
        <NumberField label="Slope (m/m)" name="slope" min="0.000001" max="1" value={0.002} />
        <NumberField label="Manning’s n" name="roughness" min=".01" max=".3" value={0.035} />
        <label>Peak (m³/s)<input name="peak_m3s" type="number" min="0" max="1000000" step="any" required value={peak} onChange={e => setPeak(e.target.value)} /></label>
      </RunForm>
      {channel && <><div className="quality-strip"><span>Bankfull capacity <strong>{fmt(channel.capacity_m3s)} m³/s</strong></span>
        <span>Velocity <strong>{fmt(channel.velocity_ms)} m/s</strong></span>
        <b className={channel.margin_m3s < 0 ? "over" : ""}>{channel.margin_m3s < 0 ? "Exceeds capacity by " : "Remaining capacity "}{fmt(Math.abs(channel.margin_m3s))} m³/s</b>
      </div><p className="small-note">{channel.warning}</p></>}
    </section>
    {model && <div className="print-guide">
      <h3>How to read the evaluation</h3>
      <p>The Curve Number estimates event runoff depth. The regression uses rainfall depth, duration, average intensity, fitted runoff and average runoff rate to estimate peak flow. The two models use the same training storms.</p>
      <p>Compare ridge RMSE with the training-mean baseline. A smaller error means that the model improved on a constant prediction for this test set. The horizontal axis follows successive events, with equal spacing between storms.</p>
      <p>The channel calculation uses the peak entered above. Its margin is the bankfull flow minus that input. Check the input source before comparing with the regression results.</p>
    </div>}
    <section className="panel lab" id="surface">
      <div className="panel-heading"><div><div className="panel-kicker">EXPERIMENTAL · 2D ROUTING</div><h2>Surface water depth</h2></div><Waves size={20} /></div>
      <p className="panel-description">Apply a uniform pulse of rainfall excess after losses, then allow an equal period for drainage. The map shows the maximum depth reached in each cell. This is a separate scenario from the channel check.</p>
      <div className="source-picker">
        <label className="upload-button">Choose GeoTIFF<input hidden type="file" accept=".tif,.tiff" onChange={e => {
          setDem(e.target.files[0]); update("terrain", null); e.target.value = "";
        }} /></label>
        <span>{dem?.name || "Synthetic valley · 30 m cells"}</span>
        {dem && <button className="text-button" onClick={() => { setDem(null); update("terrain", null); }}>Use demo</button>}
      </div>
      <p className="small-note">North-up projected DEM · metres · up to 10,000 cells. Uploaded terrain uses the <a href="#gis-section">GIS outlet</a> ({outlet.outlet_longitude}, {outlet.outlet_latitude}) and snap radius.</p>
      <RunForm title="Map depth" reset={() => update("terrain", null)}
        submit={async values => update("terrain", await experiment("hydraulics/surface", dem ? { ...values, ...outlet } : values, dem))}>
        <NumberField label="Excess depth (mm)" name="excess_mm" value={terrain?.surface.excess_mm ?? 45} min="0" max="500" />
        <NumberField label="Pulse (min)" name="minutes" value={30} min="1" max="60" step="1" />
        <NumberField label="Surface Manning’s n" name="roughness" value={0.04} min=".01" max=".3" />
      </RunForm>
      {terrain && <DepthMap terrain={terrain} />}
    </section>
    {terrain && <div className="print-guide">
      <h3>Surface model assumptions</h3>
      <p>The map combines each cell’s peak over {terrain.surface.minutes * 2} minutes. These peaks can occur at different times. The shaded area therefore does not represent simultaneous flooding.</p>
      <p>Each cell is {terrain.surface.cell_width_m} m wide and {terrain.surface.cell_height_m} m high. The model distributes rainfall excess uniformly, exchanges water between adjacent cells and allows outflow at the selected drain. The area statistic counts cells that reached at least 5 cm.</p>
      <p>Water balance checks numerical accounting. It cannot establish accuracy against a real flood. Compare with surveyed terrain, measured flows and independently mapped inundation before any engineering application.</p>
    </div>}
  </div>;
}
