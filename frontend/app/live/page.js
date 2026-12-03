"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
export default function Live(){
 const [id,setId]=useState(""),[data,setData]=useState(null),[error,setError]=useState("");
 async function load(){
  if(!id)return;
  setError("");
  try{const r=await fetch(API+"/api/v1/matches/"+id+"/live",{cache:"no-store"});if(!r.ok)throw Error(await r.text());setData(await r.json())}
  catch(e){setError(e.message)}
 }
 useEffect(()=>{
  if(!id)return;
  load();
  const timer=setInterval(load,5000);
  return()=>clearInterval(timer);
 },[id]);
 return <main className="platform-page"><p className="eyebrow">IN-PLAY CENTRE</p><h1>Live match state</h1><p className="muted">This page refreshes persisted live state every five seconds. Actual event frequency depends on the configured provider feed and worker poll interval.</p><div className="platform-toolbar"><input type="number" min="1" placeholder="Match ID" value={id} onChange={e=>setId(e.target.value)}/><button disabled={!id} onClick={load}>Refresh now</button></div>{error&&<p className="error">{error}</p>}{data&&<section className="panel"><h3>Match #{data.match_id}</h3><p>{data.available?(data.fresh?"Feed fresh":"Feed stale — probability suppressed"):"No live feed received"}</p>{data.state&&<pre>{JSON.stringify(data.state,null,2)}</pre>}{data.prediction?<div><h3>Experimental live probability</h3><p>Home {(data.prediction.home*100).toFixed(1)}% · Draw {(data.prediction.draw*100).toFixed(1)}% · Away {(data.prediction.away*100).toFixed(1)}%</p><small>{data.prediction.model_version} · {data.prediction.status}</small><p className="muted">{data.prediction.pre_match_prior_used?("Adjusted with pre-match prediction #"+data.prediction.pre_match_prediction_id):"No pre-match prior available; score-state heuristic only"}</p></div>:<p>No current probability snapshot.</p>}</section>}</main>
}
