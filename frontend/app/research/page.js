"use client";
import {useEffect,useState} from "react";
import {apiFetch} from "../../lib/api";
import {useAuth} from "../../components/AuthProvider";
const EXAMPLE=JSON.stringify([{
 evidence_type:"player_availability",subject_type:"team",subject_key:"TEAM_ID",
 value:{status:"injured"},confidence:0.9,expires_at:"2027-01-01T00:00:00+00:00"
}],null,2);
export default function Research(){
 const {user}=useAuth();
 const [sport,setSport]=useState("cricket"),[title,setTitle]=useState(""),[source,setSource]=useState(""),[url,setUrl]=useState(""),[matchId,setMatchId]=useState(""),[contentText,setContentText]=useState(""),[structured,setStructured]=useState(""),[query,setQuery]=useState(""),[result,setResult]=useState(null),[error,setError]=useState(""),[queueStatus,setQueueStatus]=useState("pending"),[queue,setQueue]=useState([]),[busy,setBusy]=useState(false);
 async function send(path,body,method="POST"){
  const response=await apiFetch(path,{method,headers:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body),cache:"no-store"});
  const data=await response.json();if(!response.ok)throw Error(data.detail||"API request failed");return data;
 }
 async function loadQueue(){
  if(user?.role!=="admin"){setQueue([]);return}
  try{const data=await send("/api/v1/evidence/review-queue?status="+queueStatus+"&limit=100",undefined,"GET");setQueue(data.items||[]);setError("")}
  catch(e){setError(e.message)}
 }
 useEffect(()=>{loadQueue()},[queueStatus,user?.role]);
 async function ingest(){
  setBusy(true);setError("");
  try{
   let evidence=[];
   if(structured.trim()){evidence=JSON.parse(structured);if(!Array.isArray(evidence))throw Error("Structured evidence must be a JSON array")}
   const body={sport,title,source_name:source,source_url:url||null,content:contentText};
   if(matchId.trim())body.match_id=Number(matchId);
   if(evidence.length)body.structured_evidence=evidence;
   const data=await send("/api/v1/research/documents",body);setResult(data);await loadQueue();
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function ask(path){
  setBusy(true);setError("");
  try{setResult(await send(path,{query,sport}))}catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function review(item,decision){
  setBusy(true);setError("");
  try{
   const reviewer=encodeURIComponent(user?.email||"research-reviewer");
   const path=decision==="verify"?"/api/v1/evidence/"+item.id+"/verify?verified_by="+reviewer:
    "/api/v1/evidence/"+item.id+"/resolve?decision="+decision+"&reviewed_by="+reviewer;
   const data=await send(path,undefined);setResult(data);await loadQueue();
  }catch(e){setError(e.message)}finally{setBusy(false)}
 }
 return <main className="platform-page">
  <p className="eyebrow">RESEARCH & RETRIEVAL</p><h1>Sports knowledge base</h1>
  <p className="muted">Index permitted source material, retrieve grounded passages and review structured claims before they influence prediction features. This tool does not crawl the web or verify publishers automatically.</p>
  <section className="panel">
   <h3>Ingest research document</h3>
   <div className="platform-toolbar"><select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket</option><option value="football">Football</option></select><input placeholder="Document title" value={title} onChange={e=>setTitle(e.target.value)}/><input placeholder="Publisher / source" value={source} onChange={e=>setSource(e.target.value)}/></div>
   <div className="platform-toolbar"><input placeholder="Source URL" value={url} onChange={e=>setUrl(e.target.value)}/><input type="number" min="1" placeholder="Match ID (required for evidence)" value={matchId} onChange={e=>setMatchId(e.target.value)}/></div>
   <textarea rows="7" placeholder="Paste permitted source text (minimum 40 characters)" value={contentText} onChange={e=>setContentText(e.target.value)}/>
   <details className="advanced-evidence"><summary>Optional structured evidence (JSON)</summary><p className="muted">Evidence is stored as pending. Only verified, sufficiently confident and time-valid evidence can enter model features.</p><textarea rows="8" placeholder={EXAMPLE} value={structured} onChange={e=>setStructured(e.target.value)}/></details>
   <button disabled={busy||!user||!title||!source||contentText.length<40} onClick={ingest}>Ingest and index</button>{!user&&<p className="muted">Sign in to ingest documents and submit evidence.</p>}
  </section>
  <section className="panel">
   <h3>Ask a grounded question</h3>
   <div className="platform-toolbar"><input placeholder="Ask about a team, player or match" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={busy||query.length<2} onClick={()=>ask("/api/v1/research/answer")}>Ask RAG</button><button className="secondary" disabled={busy||query.length<2} onClick={()=>ask("/api/v1/research/search")}>Retrieve sources</button></div>
  </section>
  <section className="panel">
   {user?.role==="admin"?<>
    <div className="platform-toolbar"><div><h3>Evidence review queue</h3><p className="muted">Review source claims before they become prediction features.</p></div><select value={queueStatus} onChange={e=>setQueueStatus(e.target.value)}><option value="pending">Pending</option><option value="conflicted">Conflicted</option></select><button className="secondary" onClick={loadQueue}>Refresh queue</button></div>
    {queue.length?queue.map(item=><article className="platform-row evidence-item" key={item.id}>
     <div className="platform-toolbar"><b>#{item.id} · {item.evidence_type}</b><span className={"model-status "+item.status}>{item.status}</span></div>
     <p>{item.subject_type}{item.subject_key?" · "+item.subject_key:""} · confidence {Number(item.confidence).toFixed(2)}</p>
     <pre>{JSON.stringify(item.value,null,2)}</pre>
     <small>{item.source_name}{item.source_url?" · "+item.source_url:""} · observed {new Date(item.observed_at).toLocaleString()}</small>
     <div className="platform-toolbar">{item.status==="pending"&&<button disabled={busy} onClick={()=>review(item,"verify")}>Verify claim</button>}{item.status==="conflicted"&&<><button disabled={busy} onClick={()=>review(item,"accept")}>Accept this value</button><button className="secondary" disabled={busy} onClick={()=>review(item,"reject")}>Reject conflict group</button></>}</div>
    </article>):<p>No {queueStatus} evidence items.</p>}
   </>:<><h3>Evidence review queue</h3><p className="muted">{user?"Administrator role required to verify or resolve evidence.":"Sign in to submit documents. Administrator access is required to review evidence."}</p></>}
  </section>
  {result&&<section className="panel"><div className="platform-toolbar"><h3>Latest result</h3><button className="secondary" onClick={()=>setResult(null)}>Dismiss</button></div><pre>{JSON.stringify(result,null,2)}</pre></section>}
  {error&&<p className="error">{error}</p>}
 </main>
}
