"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";\nconst TOKEN_KEY="sports_predictor_session";\nfunction authHeaders(){const token=typeof window!=="undefined"?localStorage.getItem(TOKEN_KEY):"";return token?{Authorization:"Bearer "+token}:{}}
function freshness(value){if(value==="fresh")return "Fresh";if(value==="stale")return "Stale";if(value==="not_configured")return "Not configured";if(value==="configured_never_synced")return "Configured · awaiting first sync";if(value==="configured_no_active_feed_data")return "Configured · no live data yet";if(value==="configured_no_documents")return "Configured · awaiting documents";return value||"Unknown";}
export default function Operations(){
 const [jobs,setJobs]=useState([]),[alerts,setAlerts]=useState([]),[providers,setProviders]=useState(null),[error,setError]=useState(""),[unreadOnly,setUnreadOnly]=useState(false),[lastChecked,setLastChecked]=useState(null);
 async function load(){
  try{
   const [j,n,p]=await Promise.all([
    fetch(API+"/api/v1/jobs",{headers:authHeaders(),cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Jobs API unavailable");return r.json()}),
    fetch(API+"/api/v1/notifications?limit=100",{headers:authHeaders(),cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Notifications API unavailable");return r.json()}),
    fetch(API+"/api/v1/providers/status",{headers:authHeaders(),cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Provider status API unavailable");return r.json()})
   ]);
   setJobs(j);setAlerts(unreadOnly?n.filter(item=>!item.read_at):n);setProviders(p);setLastChecked(new Date());setError("");
  }catch(e){setError(e.message)}
 }
 useEffect(()=>{load();const timer=setInterval(load,30000);return()=>clearInterval(timer)},[unreadOnly]);
 async function markRead(id){
  try{const r=await fetch(API+"/api/v1/notifications/"+id+"/read",{method:"POST",headers:authHeaders()});if(!r.ok)throw Error(await r.text());await load()}
  catch(e){setError(e.message)}
 }
 const unread=alerts.filter(item=>!item.read_at).length;
 return <main className="platform-page">
  <p className="eyebrow">SYSTEM OPERATIONS</p><h1>Data feeds, jobs & notifications</h1>
  <p className="muted">Administrator-only provider diagnostics, background job operations and your account-scoped in-app notifications. Sign in with an administrator account to view operational data.</p>
  <div className="platform-toolbar"><button className="secondary" onClick={load}>Refresh now</button><small>{lastChecked?"Last checked "+lastChecked.toLocaleTimeString():"Loading status…"}</small></div>
  {error&&<p className="error">{error}</p>}
  <section className="panel">
   <h3>Provider readiness</h3>
   {providers?<><p className="muted">Checked {new Date(providers.checked_at).toLocaleString()}</p>{providers.providers.map(p=><article className="platform-row" key={p.sport}><b>{p.sport.toUpperCase()} · {p.provider}</b><span>Fixtures: {freshness(p.fixtures.status)}{p.fixtures.age_seconds!==null&&p.fixtures.age_seconds!==undefined?" · "+Math.round(p.fixtures.age_seconds/3600)+"h ago":""}</span><span>Live: {freshness(p.live.status)}{p.live.age_seconds!==null&&p.live.age_seconds!==undefined?" · "+p.live.age_seconds+"s ago":""}</span><small>Fixture feed {p.fixtures.configured?"configured":"not configured"} · Live feed {p.live.configured?"configured":"not configured"} · Provider token {p.live.token_configured?"configured":"not configured"}</small></article>)}<article className="platform-row"><b>Research feed</b><span>{freshness(providers.research.status)}</span><small>{providers.research.configured?"Feed URL configured":"No research feed configured"}</small></article></>:<p>Loading provider diagnostics…</p>}
  </section>
  <section className="panel"><div className="platform-toolbar"><h3>Background jobs</h3><span>{jobs.length} recent jobs</span></div>{jobs.length?jobs.map(job=><article className="platform-row" key={job.id}><b>#{job.id} · {job.job_type}</b><span>{job.status} · attempts {job.attempts}</span>{job.last_error&&<small>{job.last_error}</small>}</article>):<p>No jobs queued.</p>}</section>
  <section className="panel">
   <div className="platform-toolbar"><div><h3>Notifications</h3><p className="muted">New alerts are checked automatically every 30 seconds.</p></div><label className="inline-toggle"><input type="checkbox" checked={unreadOnly} onChange={e=>setUnreadOnly(e.target.checked)}/> Unread only</label><b>{unread} unread</b></div>
   {alerts.length?alerts.map(item=><article className={"platform-row notification-item "+(item.read_at?"read":"unread")} key={item.id}><b>{item.title}</b><span>{item.body}</span><small>{item.type} · {new Date(item.created_at).toLocaleString()}</small>{!item.read_at&&<button className="secondary" onClick={()=>markRead(item.id)}>Mark read</button>}</article>):<p>No {unreadOnly?"unread ":""}notifications.</p>}
  </section>
 </main>
}
