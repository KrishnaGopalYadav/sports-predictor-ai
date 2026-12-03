"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
export default function Research(){
 const [sport,setSport]=useState("cricket"),[title,setTitle]=useState(""),[source,setSource]=useState(""),[url,setUrl]=useState(""),[content,setContent]=useState(""),[query,setQuery]=useState(""),[result,setResult]=useState(null),[error,setError]=useState("");
 async function loadReviewQueue(status=reviewStatus){
  setReviewLoading(true);
  try{
   const r=await fetch(API+"/api/v1/evidence/review-queue?status="+encodeURIComponent(status)+"&limit=100");
   const d=await r.json();if(!r.ok)throw Error(d.detail||"Could not load evidence review queue");
   setReviewItems(d.items||[]);
  }catch(e){setError(e.message)}finally{setReviewLoading(false)}
 }
 useEffect(()=>{loadReviewQueue("pending")},[]);
 async function resolveEvidence(id,decision){
  setError("");
  try{
   const r=await fetch(API+"/api/v1/evidence/"+id+"/resolve?decision="+decision+"&reviewed_by=research-review-ui",{method:"POST"});
   const d=await r.json();if(!r.ok)throw Error(d.detail||"Evidence review failed");
   await loadReviewQueue(reviewStatus);
  }catch(e){setError(e.message)}
 }
 async function send(path,body){setError("");try{const r=await fetch(API+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw Error(d.detail||"API request failed");return d}catch(e){setError(e.message);return null}}
 return <main className="platform-page"><p className="eyebrow">RESEARCH & RETRIEVAL</p><h1>Sports knowledge base</h1><p className="muted">Ingest source-attributed material, retrieve relevant chunks and ask questions grounded in retrieved evidence. Configure local Ollama embeddings and chat models for full local RAG.</p>
 <section className="panel"><h3>Ingest research document</h3><div className="platform-toolbar"><select value={sport} onChange={e=>setSport(e.target.value)}><option value="cricket">Cricket</option><option value="football">Football</option></select><input placeholder="Document title" value={title} onChange={e=>setTitle(e.target.value)}/><input placeholder="Publisher / source" value={source} onChange={e=>setSource(e.target.value)}/></div><input placeholder="Source URL" value={url} onChange={e=>setUrl(e.target.value)}/><textarea rows="7" placeholder="Paste permitted source text (minimum 40 characters)" value={content} onChange={e=>setContent(e.target.value)}/><button disabled={!title||!source||content.length<40} onClick={async()=>{const r=await send("/api/v1/research/documents",{sport,title,source_name:source,source_url:url||null,content});if(r)setResult(r)}}>Ingest and index</button></section>
 <section className="panel"><h3>Evidence verification queue</h3><p className="muted">Research documents can create structured match evidence, but it cannot affect predictions until a reviewer verifies it. Conflicting claims are quarantined for a human decision.</p><div className="platform-toolbar"><select value={reviewStatus} onChange={e=>{setReviewStatus(e.target.value);loadReviewQueue(e.target.value)}}><option value="pending">Pending review</option><option value="conflicted">Conflicting claims</option></select><button onClick={()=>loadReviewQueue()}>Refresh queue</button><span className="muted">{reviewLoading?"Loading…":reviewItems.length+" item(s)"}</span></div>{reviewItems.length===0&&!reviewLoading&&<p className="muted">No items in this queue.</p>}{reviewItems.map(item=><article className="panel" key={item.id}><div className="platform-toolbar"><strong>#{item.id} · Match {item.match_id} · {item.evidence_type}</strong><span>{item.status}</span></div><p>{item.subject_type}{item.subject_key?" · "+item.subject_key:""} — {JSON.stringify(item.value)}</p><p className="muted">Source: {item.source_name}{item.source_url?" · "+item.source_url:""} · Confidence: {item.confidence} · Observed: {item.observed_at}</p>{item.status==="conflicted"&&<div className="platform-toolbar"><button onClick={()=>resolveEvidence(item.id,"accept")}>Accept this claim</button><button className="secondary" onClick={()=>resolveEvidence(item.id,"reject")}>Reject conflict group</button></div>}{item.status==="pending"&&<button onClick={async()=>{const r=await fetch(API+"/api/v1/evidence/"+item.id+"/verify?verified_by=research-review-ui",{method:"POST"});const d=await r.json();if(!r.ok)setError(d.detail||"Verification failed");else loadReviewQueue()}}>Verify evidence</button>}</article>)}</section>
 <section className="panel"><h3>Ask a grounded question</h3><div className="platform-toolbar"><input placeholder="Ask about a team, player or match" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={query.length<2} onClick={async()=>{const r=await send("/api/v1/research/answer",{query,sport});if(r)setResult(r)}}>Ask RAG</button><button disabled={query.length<2} onClick={async()=>{const r=await send("/api/v1/research/search",{query,sport});if(r)setResult(r)}}>Retrieve sources</button></div>{result&&<pre>{JSON.stringify(result,null,2)}</pre>}</section>{error&&<p className="error">{error}</p>}</main>
}
