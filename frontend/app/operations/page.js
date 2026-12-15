"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
function freshness(value){if(value==="fresh")return "Fresh";if(value==="stale")return "Stale";if(value==="not_configured")return "Not configured";if(value==="configured_never_synced")return "Configured · awaiting first sync";if(value==="configured_no_active_feed_data")return "Configured · no live data yet";if(value==="configured_no_documents")return "Configured · awaiting documents";return value||"Unknown";}
export default function Operations(){
 const [jobs,setJobs]=useState([]),[alerts,setAlerts]=useState([]),[providers,setProviders]=useState(null),[coverage,setCoverage]=useState(null),[user,setUser]=useState(null),[error,setError]=useState(""),[unreadOnly,setUnreadOnly]=useState(false),[lastChecked,setLastChecked]=useState(null);
 async function load(){
  try{
   const me=await fetch(API+"/api/v1/auth/me",{credentials:"include",cache:"no-store"});
   if(!me.ok)throw Error("Your session has expired. Sign in again.");
   const current=await me.json();setUser(current);
   const n=await fetch(API+"/api/v1/notifications?limit=100",{credentials:"include",cache:"no-store"});
   if(!n.ok)throw Error("Unable to load account notifications");
   const notifications=await n.json();setAlerts(unreadOnly?notifications.filter(item=>!item.read_at):notifications);
   if(current.role==="admin"){
    const [j,p,c]=await Promise.all([
     fetch(API+"/api/v1/jobs",{credentials:"include",cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Jobs API unavailable");return r.json()}),
     fetch(API+"/api/v1/providers/status",{credentials:"include",cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Provider status API unavailable");return r.json()}),
     fetch(API+"/api/v1/data/coverage",{credentials:"include",cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Data coverage API unavailable");return r.json()})
    ]);
    setJobs(j);setProviders(p);setCoverage(c);
   }else{setJobs([]);setProviders(null);setCoverage(null)}
   setLastChecked(new Date());setError("");
  }catch(e){setError(e.message)}
 }
 useEffect(()=>{load();const timer=setInterval(load,30000);return()=>clearInterval(timer)},[unreadOnly]);
 async function markRead(id){
  try{const r=await fetch(API+"/api/v1/notifications/"+id+"/read",{method:"POST",credentials:"include",headers:{"Content-Type":"application/json"}});if(!r.ok)throw Error(await r.text());await load()}
  catch(e){setError(e.message)}
 }
 const unread=alerts.filter(item=>!item.read_at).length;
 return <main className="platform-page">
  <p className="eyebrow">WORKSPACE & OPERATIONS</p><h1>Notifications & system status</h1>
  <p className="muted">Your notifications are private to your account. Provider diagnostics and background-job details are restricted to administrator accounts.</p>
  {user&&<p className="account-status">Signed in as <b>{user.email}</b> · {user.role}</p>}
  <div className="platform-toolbar"><button className="secondary" onClick={load}>Refresh now</button><small>{lastChecked?"Last checked "+lastChecked.toLocaleTimeString():""}</small></div>
  {error&&<p className="error">{error} <a href="/account">Open account</a></p>}
  {user?.role==="admin"&&<>
   <section className="panel"><h3>Provider readiness</h3>
    {providers?<><p className="muted">Checked {new Date(providers.checked_at).toLocaleString()}</p>{providers.providers.map(p=><article className="platform-row" key={p.sport}><b>{p.sport.toUpperCase()} · {p.provider}</b><span>Fixtures: {freshness(p.fixtures.status)}{p.fixtures.age_seconds!==null&&p.fixtures.age_seconds!==undefined?" · "+Math.round(p.fixtures.age_seconds/3600)+"h ago":""}</span><span>Live: {freshness(p.live.status)}{p.live.age_seconds!==null&&p.live.age_seconds!==undefined?" · "+p.live.age_seconds+"s ago":""}</span><small>Fixture feed {p.fixtures.configured?"configured":"not configured"} · Live feed {p.live.configured?"configured":"not configured"} · Provider token {p.live.token_configured?"configured":"not configured"}</small></article>)}<article className="platform-row"><b>Research feed</b><span>{freshness(providers.research.status)}</span><small>{providers.research.configured?"Feed URL configured":"No research feed configured"}</small></article></>:<p>Loading provider diagnostics…</p>}
   </section>
   <section className="panel"><h3>Persisted data coverage</h3>
    {coverage?<><p className="muted">{coverage.scope} · {new Date(coverage.generated_at).toLocaleString()}</p>
     {["cricket","football"].map(sport=>{const d=coverage.sports[sport];const pct=sport==="cricket"?d.structured_data.completed_match_scorecard_coverage_pct:d.structured_data.completed_match_stat_coverage_pct;return <article className="platform-row" key={sport}>
      <b>{sport.toUpperCase()}</b><span>{d.matches.total} matches · {d.matches.completed} completed · {d.matches.scheduled} upcoming · {d.matches.live} live</span>
      <span>{d.entities.teams} teams · {d.entities.players} players · {d.entities.competitions} competitions · {d.entities.venues} venues</span>
      <span>{sport==="cricket"?d.structured_data.innings+" innings · "+d.structured_data.batting_performances+" batting · "+d.structured_data.bowling_performances+" bowling · "+d.structured_data.delivery_events+" deliveries":d.structured_data.match_stat_records+" match stat rows · "+d.structured_data.player_match_stat_records+" player stat rows · "+d.structured_data.event_records+" event records"}</span>
      <small>Completed-match structured-data coverage: {pct===null?"Not measurable":pct+"%"} · Competition metadata: {d.matches.competition_metadata_coverage_pct===null?"N/A":d.matches.competition_metadata_coverage_pct+"%"} · Venue metadata: {d.matches.venue_metadata_coverage_pct===null?"N/A":d.matches.venue_metadata_coverage_pct+"%"}</small>
      {sport==="football"&&<small>Event coverage: {d.structured_data.completed_matches_with_events}/{d.matches.completed} ({d.structured_data.completed_match_event_coverage_pct===null?"N/A":d.structured_data.completed_match_event_coverage_pct+"%"}) · No events: {d.structured_data.completed_matches_without_events} · xG coverage: {d.structured_data.completed_matches_with_xg}/{d.matches.completed} ({d.structured_data.completed_match_xg_coverage_pct===null?"N/A":d.structured_data.completed_match_xg_coverage_pct+"%"}) · Player-stat coverage: {d.structured_data.completed_matches_with_player_stats}/{d.matches.completed} ({d.structured_data.completed_match_player_stat_coverage_pct===null?"N/A":d.structured_data.completed_match_player_stat_coverage_pct+"%"})</small>}
      {sport==="cricket"&&<small>Format / gender / team type: {d.match_metadata_breakdown.map(x=>(x.match_format||"Unknown")+"/"+(x.gender||"Unknown")+"/"+(x.team_type||"Unknown")+": "+x.matches).join(" · ")||"No classified cricket matches yet"}</small>}
      {d.provider_syncs.length>0&&<small>Provider syncs: {d.provider_syncs.map(x=>x.provider+"/"+x.sync_type+" "+x.status+": "+x.runs+" runs, "+x.records_seen+" records").join(" · ")}</small>}
     </article>})}
     <small className="muted">{coverage.limitations.join(" ")}</small>
    </>:<p>Loading persisted data coverage…</p>}
   </section>
   <section className="panel"><div className="platform-toolbar"><h3>Background jobs</h3><span>{jobs.length} recent jobs</span></div>{jobs.length?jobs.map(job=><article className="platform-row" key={job.id}><b>#{job.id} · {job.job_type}</b><span>{job.status} · attempts {job.attempts}</span>{job.last_error&&<small>{job.last_error}</small>}</article>):<p>No jobs queued.</p>}</section>
  </>}
  {user?.role==="user"&&<section className="panel"><h3>Administrator diagnostics</h3><p className="muted">This account has standard user permissions. You can save matches and manage your own notifications. Operational diagnostics require an administrator account.</p></section>}
  <section className="panel">
   <div className="platform-toolbar"><div><h3>Your notifications</h3><p className="muted">New alerts are checked automatically every 30 seconds.</p></div><label className="inline-toggle"><input type="checkbox" checked={unreadOnly} onChange={e=>setUnreadOnly(e.target.checked)}/> Unread only</label><b>{unread} unread</b></div>
   {alerts.length?alerts.map(item=><article className={"platform-row notification-item "+(item.read_at?"read":"unread")} key={item.id}><b>{item.title}</b><span>{item.body}</span><small>{item.type} · {new Date(item.created_at).toLocaleString()}</small>{!item.read_at&&<button className="secondary" onClick={()=>markRead(item.id)}>Mark read</button>}</article>):<p>No {unreadOnly?"unread ":""}notifications.</p>}
  </section>
 </main>
}
