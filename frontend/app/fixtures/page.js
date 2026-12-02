"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
export default function Fixtures(){
 const [sport,setSport]=useState("cricket"),[items,setItems]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(false),[notice,setNotice]=useState("");
 async function load(){
  setBusy(true);setError("");
  try{const r=await fetch(API+"/api/v1/matches/upcoming/predictions?sport="+sport+"&horizon_days=90",{cache:"no-store"});if(!r.ok)throw Error(await r.text());const d=await r.json();setItems(d.items||[])}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function generate(){
  setBusy(true);setError("");setNotice("");
  try{const r=await fetch(API+"/api/v1/predictions/generate-upcoming",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({sport,horizon_days:90})});const d=await r.json();if(!r.ok)throw Error(d.detail||"Prediction refresh failed");setNotice("Predictions available: "+d.predictions_available+" · created/refreshed: "+d.predictions_created_or_refreshed+" · skipped: "+d.skipped_without_champion_or_features);await load()}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 useEffect(()=>{load()},[sport]);
 const pct=v=>v==null?"—":(v*100).toFixed(1)+"%";
 return <main className="platform-page"><p className="eyebrow">MATCH SCHEDULE</p><h1>Upcoming fixtures & predictions</h1><p className="muted">Fixtures are sourced from synchronized provider feeds. Predictions use the promoted champion and the latest completed historical matches available before each fixture.</p><div className="platform-toolbar"><select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket</option><option value="football">Football</option></select><button onClick={load}>Refresh list</button><button disabled={busy} onClick={generate}>Generate / refresh predictions</button></div>{notice&&<p className="notice">{notice}</p>}{error&&<p className="error">{error}</p>}{busy?<p>Loading…</p>:items.length===0?<section className="panel">No upcoming fixtures are currently stored. Configure a provider feed and run the worker to synchronize its schedule.</section>:<div className="platform-grid">{items.map(m=><article className="panel" key={m.match_id}><small>{m.competition||m.sport}</small><h3>{m.home_team} vs {m.away_team}</h3><p>{new Date(m.scheduled_at).toLocaleString()}</p><small>Match ID {m.match_id}</small>{m.prediction?<div className="prediction-mini"><b>{m.prediction.model_version}</b><p>Home {pct(m.prediction.home)} · Draw {pct(m.prediction.draw)} · Away {pct(m.prediction.away)}</p></div>:<p className="muted">No trained champion prediction yet.</p>}</article>)}</div>}</main>
}
