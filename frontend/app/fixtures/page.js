"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
const TOKEN_KEY="sports_predictor_session";
function authHeaders(){const token=typeof window!=="undefined"?localStorage.getItem(TOKEN_KEY):"";return token?{Authorization:"Bearer "+token}:{}}
export default function Fixtures(){
 const [sport,setSport]=useState("cricket"),[items,setItems]=useState([]),[error,setError]=useState(""),[busy,setBusy]=useState(false),[notice,setNotice]=useState(""),[savedIds,setSavedIds]=useState([]),[accountReady,setAccountReady]=useState(false);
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
 async function loadSaved(){const token=typeof window!=="undefined"?localStorage.getItem(TOKEN_KEY):"";if(!token){setAccountReady(false);setSavedIds([]);return}try{const r=await fetch(API+"/api/v1/account/saved-matches",{headers:authHeaders(),cache:"no-store"});if(r.ok){const rows=await r.json();setSavedIds(rows.map(x=>x.match_id));setAccountReady(true)}else setAccountReady(false)}catch{setAccountReady(false)}}
 async function toggleSaved(matchId){const isSaved=savedIds.includes(matchId);try{const r=await fetch(API+"/api/v1/account/saved-matches/"+matchId,{method:isSaved?"DELETE":"POST",headers:authHeaders()});if(!r.ok)throw Error(await r.text());setSavedIds(ids=>isSaved?ids.filter(x=>x!==matchId):[...ids,matchId])}catch(e){setError(e.message)}}
 useEffect(()=>{load();loadSaved()},[sport]);
 const pct=v=>v==null?"—":(v*100).toFixed(1)+"%";
 return <main className="platform-page"><p className="eyebrow">MATCH SCHEDULE</p><h1>Upcoming fixtures & predictions</h1><p className="muted">Fixtures are sourced from synchronized provider feeds. Predictions use the promoted champion and the latest completed historical matches available before each fixture.</p><div className="platform-toolbar"><select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket</option><option value="football">Football</option></select><button onClick={load}>Refresh list</button><button disabled={busy} onClick={generate}>Generate / refresh predictions</button></div>{notice&&<p className="notice">{notice}</p>}{error&&<p className="error">{error}</p>}{busy?<p>Loading…</p>:items.length===0?<section className="panel">No upcoming fixtures are currently stored. Configure a provider feed and run the worker to synchronize its schedule.</section>:<div className="platform-grid">{items.map(m=><article className="panel" key={m.match_id}><small>{m.competition||m.sport}</small><h3>{m.home_team} vs {m.away_team}</h3><p>{new Date(m.scheduled_at).toLocaleString()}</p><div className="fixture-card-actions"><small>Match ID {m.match_id}</small>{accountReady?<button className="secondary" onClick={()=>toggleSaved(m.match_id)}>{savedIds.includes(m.match_id)?"★ Saved":"☆ Save match"}</button>:<a href="/account">Sign in to save</a>}</div>{m.prediction?<div className="prediction-mini"><b>{m.prediction.model_version}</b><p>Home {pct(m.prediction.home)} · Draw {pct(m.prediction.draw)} · Away {pct(m.prediction.away)}</p></div>:<p className="muted">No trained champion prediction yet.</p>}</article>)}</div>}</main>
}
