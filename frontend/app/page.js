"use client";

import { useEffect, useMemo, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
const nav = ["Overview", "Cricket", "Football", "Match predictor", "Player forecasts", "Accuracy lab", "Learning lab", "Data sources"];

export default function Home() {
  const [section, setSection] = useState("Overview");
  const [sport, setSport] = useState("cricket");
  const [homeRating, setHomeRating] = useState("1550");
  const [awayRating, setAwayRating] = useState("1500");
  const [baseline, setBaseline] = useState(null);
  const [player, setPlayer] = useState(null);
  const [availability, setAvailability] = useState("1");
  const [simulation, setSimulation] = useState(null);
  const [overview, setOverview] = useState(null);
  const [events, setEvents] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [apiState, setApiState] = useState("checking");
  const [backtestSport, setBacktestSport] = useState("cricket");
  const [backtest, setBacktest] = useState(null);
  const [evidenceMatchId, setEvidenceMatchId] = useState("");
  const [evidenceType, setEvidenceType] = useState("player_availability");
  const [evidenceSubject, setEvidenceSubject] = useState("");
  const [evidenceSource, setEvidenceSource] = useState("");
  const [evidenceObservedAt, setEvidenceObservedAt] = useState("");
  const [evidenceValue, setEvidenceValue] = useState('{"available":true}');
  const [evidenceResult, setEvidenceResult] = useState(null);

  async function request(path, options) {
    const response = await fetch(API + path, { ...options, headers: { "Content-Type": "application/json", ...(options?.headers || {}) }, cache: "no-store" });
    if (!response.ok) throw new Error((await response.text()) || "API request failed");
    return response.json();
  }
  useEffect(() => {
    request("/health").then(() => setApiState("connected")).catch(() => setApiState("offline"));
    request("/api/v1/analytics/overview").then(setOverview).catch(() => {});
    request("/api/v1/learning/events").then(setEvents).catch(() => {});
  }, []);
  async function predict() {
    setBusy(true); setError("");
    try { setBaseline(await request("/api/v1/predictions/baseline", { method:"POST", body:JSON.stringify({sport, home_rating:Number(homeRating), away_rating:Number(awayRating)}) })); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function forecastPlayer() {
    setBusy(true); setError("");
    try { setPlayer(await request("/api/v1/players/predict", { method:"POST", body:JSON.stringify({sport, role:sport === "cricket" ? "batter" : "forward", expected_minutes:sport === "cricket" ? 20 : 90, recent_rate:sport === "cricket" ? 32 : .3, availability:Number(availability)}) })); }
    catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function runSimulation() {
    setBusy(true); setError("");
    try {
      setSimulation(await request("/api/v1/simulation/run", {method:"POST", body:"{}"}));
      setEvents(await request("/api/v1/learning/events"));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function runBacktest() {
    setBusy(true); setError("");
    try {
      setBacktest(await request("/api/v1/backtests/elo", {
        method: "POST", body: JSON.stringify({ sport: backtestSport })
      }));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function submitEvidence() {
    setBusy(true); setError("");
    try {
      const payload = {
        match_id: Number(evidenceMatchId),
        evidence_type: evidenceType,
        subject_type: "player",
        subject_key: evidenceSubject,
        value: JSON.parse(evidenceValue),
        source_name: evidenceSource,
        observed_at: new Date(evidenceObservedAt).toISOString(),
        confidence: 0.5
      };
      setEvidenceResult(await request("/api/v1/evidence", {
        method: "POST", body: JSON.stringify(payload)
      }));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  async function verifyEvidence(id) {
    setBusy(true); setError("");
    try {
      setEvidenceResult(await request(`/api/v1/evidence/${id}/verify`, {
        method: "POST", body: "{}"
      }));
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  }
  const probabilities = useMemo(() => baseline?.probabilities || {}, [baseline]);
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">S</div><div><b>SPORTS<span>INTELLIGENCE</span></b><small>PRIVATE RESEARCH LAB</small></div></div>
        <div className="workspace">WORKSPACE <span>LOCAL</span></div>
        <nav>{nav.map((item, i) => <button key={item} onClick={() => setSection(item)} className={section === item ? "active" : ""}><span className="nav-icon">{["⌂","◉","◎","⌁","♙","▥","⟳","◫"][i]}</span>{item}{section === item && <i/>}</button>)}</nav>
        <div className="sidebar-bottom"><div className="status-dot"/> Local research environment <small>Model release · R1 baseline</small></div>
      </aside>
      <main className="main">
        <header><div><div className="eyebrow">SPORTS PREDICTOR / {section.toUpperCase()}</div><h1>{section}</h1><p>Evidence-led forecasts. Transparent model behaviour. Controlled learning.</p></div><div className={"connection "+apiState}><i/>{apiState === "connected" ? "API connected" : apiState === "offline" ? "API offline" : "Connecting"}</div></header>
        {error && <div className="error">{error}</div>}
        {section === "Overview" && <>
          <section className="hero"><div><div className="pill">◈ RESEARCH RELEASE 1.0</div><h2>Make every prediction<br/><em>measurable.</em></h2><p>One workspace for cricket and football intelligence — from pre-match probabilities to post-match evaluation and governed model improvement.</p><button className="primary" onClick={() => setSection("Match predictor")}>Explore predictions <b>↗</b></button></div><div className="hero-art"><div className="orbit orbit-a"/><div className="orbit orbit-b"/><div className="ball">S</div><div className="orbit-label label-a">CRICKET · T20</div><div className="orbit-label label-b">FOOTBALL · 90'</div></div></section>
          <div className="section-head"><div><span>YOUR RESEARCH DATA</span><h3>Workspace at a glance</h3></div><small>Live from your local database</small></div>
          <div className="stats">{[["Matches tracked",overview?.matches ?? "—","◷"],["Teams indexed",overview?.teams ?? "—","⌘"],["Players indexed",overview?.players ?? "—","♙"],["Predictions saved",overview?.predictions ?? "—","⌁"]].map(([label,value,icon])=><article className="stat" key={label}><div>{label}<span>{icon}</span></div><strong>{value}</strong><small>Persisted workspace records</small></article>)}</div>
          <div className="split"><article className="panel"><div className="panel-title"><div><span>QUICK ACCESS</span><h3>Prediction engines</h3></div><b>02 SPORTS</b></div><div className="sport-row"><div className="sport-symbol cricket">C</div><div><b>Cricket intelligence</b><small>T20 · innings · player thresholds</small></div><button onClick={() => {setSport("cricket");setSection("Cricket")}}>Open ↗</button></div><div className="sport-row"><div className="sport-symbol football">F</div><div><b>Football intelligence</b><small>1X2 · goals · player output</small></div><button onClick={() => {setSport("football");setSection("Football")}}>Open ↗</button></div></article><article className="panel learning-card"><span>MODEL GOVERNANCE</span><h3>Learning, with guardrails.</h3><p>Synthetic fixtures are isolated from real evaluation. Candidate models need enough shared historical fixtures, lower log loss, non-worsening Brier score and passed leakage checks.</p><button onClick={() => setSection("Learning lab")}>View learning lab ↗</button></article></div>
        </>}
        {(section === "Cricket" || section === "Football" || section === "Match predictor") && <section className="panel workspace-panel"><div className="panel-title"><div><span>PRE-MATCH MODEL</span><h3>{section === "Cricket" ? "Cricket · T20 baseline" : section === "Football" ? "Football · 1X2 baseline" : "Match outcome estimator"}</h3></div><span className="tag">HEURISTIC R1</span></div><p className="muted">A rating-based research baseline. These are not trained-model probabilities and should not be interpreted as guaranteed outcomes.</p><div className="field-row"><label>SPORT<select value={sport} onChange={e=>{setSport(e.target.value);setBaseline(null)}}><option value="cricket">Cricket</option><option value="football">Football</option></select></label><label>HOME TEAM RATING<input value={homeRating} onChange={e=>setHomeRating(e.target.value)} type="number"/></label><label>AWAY TEAM RATING<input value={awayRating} onChange={e=>setAwayRating(e.target.value)} type="number"/></label></div><button className="primary" disabled={busy} onClick={predict}>{busy ? "Calculating…" : "Calculate probabilities →"}</button>{baseline && <div className="results"><div className="result-heading"><div><span>MODEL OUTPUT</span><h3>Outcome probabilities</h3></div><b>{baseline.model_version || "BASELINE R1"}</b></div>{Object.entries(probabilities).map(([key,value])=><div className="prob" key={key}><div><span>{key.toUpperCase()}</span><b>{(value*100).toFixed(1)}%</b></div><div className="track"><i style={{width:(value*100)+"%"}}/></div></div>)}<small>Model output is a heuristic baseline. Validate using chronological historical fixtures before relying on it.</small></div>}</section>}
        {section === "Player forecasts" && <section className="panel workspace-panel"><span>PLAYER PERFORMANCE</span><h3>Individual threshold forecast</h3><p className="muted">Poisson proxy estimates based on user-supplied expected rate, exposure and availability. Not fitted player-history models.</p><div className="field-row"><label>SPORT<select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket · Batter</option><option value="football">Football · Forward</option></select></label><label>AVAILABILITY<select value={availability} onChange={e=>setAvailability(e.target.value)}><option value="1">Available</option><option value="0.5">50% availability</option><option value="0">Unavailable</option></select></label></div><button className="primary" disabled={busy} onClick={forecastPlayer}>Generate player estimate →</button>{player && <div className="results"><h3>Expected {player.metric}: {player.expected_value}</h3>{Object.entries(player.threshold_probabilities).map(([k,v])=><div className="prob" key={k}><div><span>{player.metric} ≥ {k}</span><b>{(v*100).toFixed(1)}%</b></div><div className="track"><i style={{width:(v*100)+"%"}}/></div></div>)}<small>{player.status} · {player.model_version}</small></div>}</section>}
        {section === "Accuracy lab" && <section className="panel workspace-panel"><span>MODEL VALIDATION</span><h3>Measure before you promote</h3><p className="muted">Evaluation endpoints accept chronological, completed-match outcomes. Do not evaluate on synthetic fixtures or features observed after prediction time.</p><div className="governance-grid"><div><b>Log loss</b><p>Penalises confident incorrect predictions.</p></div><div><b>Brier score</b><p>Measures probability error across outcomes.</p></div><div><b>Walk-forward</b><p>Train only on earlier fixtures; test on later fixtures.</p></div></div><div className="notice">Run a chronological backtest on persisted completed matches. Every match is predicted before its result updates Elo; fixtures at the same kickoff time share the same pre-match ratings.</div><div className="field-row"><label>SPORT<select value={backtestSport} onChange={e=>{setBacktestSport(e.target.value);setBacktest(null)}}><option value="cricket">Cricket</option><option value="football">Football</option></select></label><button className="primary" disabled={busy} onClick={runBacktest}>{busy ? "Evaluating…" : "Run walk-forward backtest →"}</button></div>{backtest && <div className="results"><div className="result-heading"><div><span>WALK-FORWARD RESULTS</span><h3>{backtest.model_version}</h3></div><b>{backtest.count} MATCHES</b></div><div className="governance-grid"><div><b>Log loss</b><p>{backtest.log_loss == null ? "Not available" : backtest.log_loss.toFixed(4)}</p></div><div><b>Brier score</b><p>{backtest.brier_score == null ? "Not available" : backtest.brier_score.toFixed(4)}</p></div><div><b>Predictions</b><p>{backtest.predictions_recorded}</p></div></div><small>Cutoff: {backtest.source_cutoff_at || "No historical matches"} · {backtest.method}</small></div>}</section>}
        {section === "Learning lab" && <><section className="panel workspace-panel"><span>CONTROLLED SIMULATION</span><h3>Run the complete synthetic lifecycle</h3><p className="muted">Exercises a deterministic synthetic workflow and records an auditable event. It does not create real match history or change the production champion.</p><button className="primary" disabled={busy} onClick={runSimulation}>{busy ? "Running…" : "Run simulation →"}</button>{simulation && <div className="notice success">Simulation passed · {simulation.steps.length} lifecycle checks · synthetic_fixture_v1 · production model unchanged.</div>}</section><section className="panel event-panel"><div className="panel-title"><div><span>AUDIT TRAIL</span><h3>Recent learning events</h3></div><button onClick={()=>request("/api/v1/learning/events").then(setEvents)}>Refresh ↻</button></div>{events.length ? events.map(e=><div className="event" key={e.id}><i /><div><b>{e.event_type.replaceAll("_"," ")}</b><small>{e.dataset_kind} dataset · {e.status}</small></div><time>{new Date(e.created_at).toLocaleString()}</time></div>) : <p className="muted">No learning events recorded yet.</p>}</section></>}
        {section === "Data sources" && <section className="panel workspace-panel"><span>DATA PROVENANCE</span><h3>Source integrity comes first</h3><div className="source"><b>Cricsheet</b><span>Local T20 JSON ZIP ingestion · match, innings, batting, bowling and delivery events.</span><small>Historical provider adapter · no API key required for local archive</small></div><div className="source"><b>StatsBomb Open Data</b><span>Local matches/events JSON normalizer for football event data.</span><small>Research use subject to provider terms and attribution</small></div><div className="notice">Live lineups, injuries, weather and live scores are not connected to a verified provider yet. You can stage manually sourced evidence below; it remains quarantined until reviewed.</div><div className="evidence-entry"><h3>Register sourced evidence</h3><div className="field-row"><label>MATCH ID<input type="number" min="1" value={evidenceMatchId} onChange={e=>setEvidenceMatchId(e.target.value)} placeholder="Existing match ID"/></label><label>PLAYER KEY<input value={evidenceSubject} onChange={e=>setEvidenceSubject(e.target.value)} placeholder="Player ID or name"/></label></div><div className="field-row"><label>EVIDENCE TYPE<select value={evidenceType} onChange={e=>setEvidenceType(e.target.value)}><option value="player_availability">Player availability</option><option value="lineup">Confirmed lineup</option><option value="injury">Injury update</option><option value="weather">Weather</option><option value="team_news">Team news</option></select></label><label>SOURCE NAME<input value={evidenceSource} onChange={e=>setEvidenceSource(e.target.value)} placeholder="Official club report"/></label></div><div className="field-row"><label>OBSERVED AT<input type="datetime-local" value={evidenceObservedAt} onChange={e=>setEvidenceObservedAt(e.target.value)}/></label><label>VALUE (JSON)<input value={evidenceValue} onChange={e=>setEvidenceValue(e.target.value)}/></label></div><button className="primary" disabled={busy || !evidenceMatchId || !evidenceSubject || !evidenceSource || !evidenceObservedAt} onClick={submitEvidence}>{busy ? "Saving…" : "Save evidence for review →"}</button>{evidenceResult && <div className="notice"><b>Evidence #{evidenceResult.id}</b> · {evidenceResult.status}{evidenceResult.duplicate ? " · duplicate ignored" : ""}{evidenceResult.status === "pending" && <button className="secondary" disabled={busy} onClick={()=>verifyEvidence(evidenceResult.id)}>Mark reviewed and verify</button>}{evidenceResult.status === "conflicted" && <p>Conflicting evidence detected. Resolve the source conflict before using it.</p>}</div>}</div></section>}
        <footer>SPORTS PREDICTOR AI <span>LOCAL-FIRST · RESEARCH RELEASE · NOT FOR BETTING ADVICE</span></footer>
      </main>
    </div>
  );
}
