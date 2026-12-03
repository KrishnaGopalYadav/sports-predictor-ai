"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
const fmt=(value)=>value===null||value===undefined?"—":Number(value).toFixed(4);
export default function Models(){
 const [sport,setSport]=useState("cricket"),[models,setModels]=useState([]),[monitoring,setMonitoring]=useState({}),[liveEvaluation,setLiveEvaluation]=useState(null),[history,setHistory]=useState({}),[expanded,setExpanded]=useState({}),[error,setError]=useState(""),[busy,setBusy]=useState(false),[result,setResult]=useState(null);
 async function load(){
  try{
   const response=await fetch(API+"/api/v1/models?sport="+sport,{cache:"no-store"});
   if(!response.ok)throw Error(await response.text());
   const rows=await response.json();setModels(rows);
   const summaries=await Promise.all(rows.map(async model=>{
    try{const r=await fetch(API+"/api/v1/models/"+model.id+"/monitoring?limit=1",{cache:"no-store"});if(!r.ok)return [model.id,null];const d=await r.json();return [model.id,d.items?.[0]||null]}catch{return [model.id,null]}
   }));
   setMonitoring(Object.fromEntries(summaries));
   const liveResponse=await fetch(API+"/api/v1/live/evaluations/summary?sport="+sport,{cache:"no-store"});
   if(liveResponse.ok)setLiveEvaluation(await liveResponse.json());else setLiveEvaluation(null);
   setError("");
  }catch(e){setError(e.message)}
 }
 useEffect(()=>{load()},[sport]);
 async function act(path,body={}){
  setBusy(true);setError("");
  try{const r=await fetch(API+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.detail||"Request failed");setResult(d);await load()}
  catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function showHistory(model){
  const next=!expanded[model.id];setExpanded(s=>({...s,[model.id]:next}));
  if(next&&!history[model.id]){
   try{const r=await fetch(API+"/api/v1/models/"+model.id+"/monitoring?limit=15",{cache:"no-store"});if(!r.ok)throw Error(await r.text());const d=await r.json();setHistory(s=>({...s,[model.id]:d.items||[]}))}
   catch(e){setError(e.message)}
  }
 }
 return <main className="platform-page">
  <p className="eyebrow">MODEL GOVERNANCE</p><h1>Training & model registry</h1>
  <p className="muted">Chronological candidates, untouched holdout metrics, rolling performance monitoring and reversible champion promotion.</p>
  <div className="platform-toolbar">
   <select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket</option><option value="football">Football</option></select>
   <button disabled={busy} onClick={()=>act("/api/v1/models/train",{sport})}>Train candidate</button>
   <button disabled={busy} onClick={()=>act("/api/v1/models/monitoring/refresh",{sport,window_days:90,min_samples:20})}>Run monitoring</button>
   <button onClick={load}>Refresh registry</button>
  </div>
  <section className="panel">
   <div className="platform-toolbar"><div><h3>Live prediction evaluation</h3><p className="muted">Observed live snapshots scored against completed match results. This is monitoring, not proof of calibration.</p></div><b>{liveEvaluation?.count||0} evaluated snapshots</b></div>
   {liveEvaluation?.by_model?.length?<div className="platform-grid">{liveEvaluation.by_model.map(item=><article className="platform-row" key={item.model_version}><b>{item.model_version}</b><p>{item.count} snapshots · log loss {fmt(item.log_loss)} · Brier {fmt(item.brier_score)}</p></article>)}</div>:<p className="muted">No completed live snapshots have been evaluated yet. Evaluations are queued when a match with live prediction snapshots receives its completed result.</p>}
   {liveEvaluation?.confidence_buckets?.some(item=>item.count>0)&&<div><b>Confidence vs observed accuracy</b><div className="model-metrics">{liveEvaluation.confidence_buckets.filter(item=>item.count>0).map(item=><div key={item.range}><small>{item.range} · n={item.count}</small><b>{item.accuracy===null?"—":(item.accuracy*100).toFixed(1)+"% accuracy"}</b><small>Mean confidence {item.mean_confidence===null?"—":(item.mean_confidence*100).toFixed(1)+"%"}</small></div>)}</div></div>}
  </section>
  {error&&<p className="error">{error}</p>}
  {result&&<section className="panel"><div className="platform-toolbar"><h3>Latest operation</h3><button onClick={()=>setResult(null)}>Dismiss</button></div><pre>{JSON.stringify(result,null,2)}</pre></section>}
  <section className="platform-grid">
   {models.map(model=>{
    const monitor=monitoring[model.id];
    return <article className="panel" key={model.id}>
     <div className="platform-toolbar"><small>{model.sport.toUpperCase()} · {model.feature_set_version||"versioned features"}</small><b className={"model-status "+model.status}>{model.status.replaceAll("_"," ")}</b></div>
     <h3>{model.model_version}</h3><p className="muted">{model.model_name} · {new Date(model.created_at).toLocaleString()}</p>
     <div className="model-metrics"><div><small>Training</small><b>{model.train_count}</b></div><div><small>Calibration</small><b>{model.calibration_count}</b></div><div><small>Holdout</small><b>{model.test_count}</b></div></div>
     <div className="model-metrics"><div><small>Holdout log loss</small><b>{fmt(model.log_loss)}</b></div><div><small>Holdout Brier</small><b>{fmt(model.brier_score)}</b></div><div><small>Temperature</small><b>{fmt(model.temperature)}</b></div></div>
     <div className="monitor-summary">
      <div className="platform-toolbar"><b>Rolling monitoring</b><span className={"model-status "+(monitor?.status||"unknown")}>{monitor?.status||"not evaluated"}</span></div>
      {monitor?<><p>{monitor.sample_count} eligible results · {monitor.window_days}-day window</p><p>Log loss {fmt(monitor.log_loss)} · Brier {fmt(monitor.brier_score)} · ECE {fmt(monitor.expected_calibration_error)}</p>{monitor.warning_reasons?.length>0&&<ul>{monitor.warning_reasons.map(reason=><li key={reason}>{reason.replaceAll("_"," ")}</li>)}</ul>}</>:<p className="muted">No rolling evaluation recorded yet. At least 20 later pre-match predictions are needed.</p>}
     </div>
     <div className="platform-toolbar">
      {model.status==="candidate"&&<button disabled={busy} onClick={()=>act("/api/v1/models/"+model.id+"/promote")}>Promote candidate</button>}
      {(model.status==="previous_champion"||model.status==="retired")&&<button className="secondary" disabled={busy} onClick={()=>act("/api/v1/models/"+model.id+"/rollback")}>Restore as champion</button>}
      <button className="secondary" onClick={()=>showHistory(model)}>{expanded[model.id]?"Hide monitoring history":"Monitoring history"}</button>
     </div>
     {expanded[model.id]&&<div className="monitor-history">{(history[model.id]||[]).map(item=><div className="platform-row" key={item.id}><b>{item.status} · {item.sample_count} matches</b><span>{new Date(item.evaluated_at).toLocaleString()}</span><small>LL {fmt(item.log_loss)} · Brier {fmt(item.brier_score)} · ECE {fmt(item.expected_calibration_error)}</small></div>)}</div>}
    </article>
   })}
  </section>
  {!models.length&&<section className="panel"><p>No trained models for this sport yet. Training requires enough completed matches and supported outcomes.</p></section>}
 </main>
}
