"use client";
import {useEffect,useState} from "react";
const API=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
const defaults={match_alerts:true,probability_alerts:true,lineup_alerts:true,completion_alerts:true,in_app_enabled:true,push_enabled:false};
export default function Account(){
 const [mode,setMode]=useState("login"),[email,setEmail]=useState(""),[password,setPassword]=useState("");
 const [user,setUser]=useState(null),[prefs,setPrefs]=useState(defaults),[saved,setSaved]=useState([]),[busy,setBusy]=useState(false),[error,setError]=useState(""),[message,setMessage]=useState("");
 async function request(path,options={}){
  const response=await fetch(API+path,{...options,credentials:"include",headers:{"Content-Type":"application/json",...(options.headers||{})},cache:"no-store"});
  const data=await response.json().catch(()=>({detail:"Request failed"}));if(!response.ok){const error=Error(data.detail||"Request failed");error.status=response.status;throw error}return data;
 }
 async function loadAccount(){
  try{const [me,p,s]=await Promise.all([request("/api/v1/auth/me"),request("/api/v1/account/notification-preferences"),request("/api/v1/account/saved-matches")]);setUser(me);setPrefs(p);setSaved(s);return true}catch(e){if(e.status===401){setUser(null);return false}setError(e.message);return false}
 }
 useEffect(()=>{loadAccount()},[]);
 async function submit(e){
  e.preventDefault();setBusy(true);setError("");setMessage("");
  try{const result=await request("/api/v1/auth/"+(mode==="login"?"login":"register"),{method:"POST",body:JSON.stringify({email,password})});setUser(result.user);setPassword("");const loaded=await loadAccount();if(!loaded)throw Error("Sign-in succeeded, but account details could not be loaded. Retry shortly.");setMessage(mode==="login"?"Signed in successfully.":"Account created successfully.")}catch(err){setError(err.message)}finally{setBusy(false)}
 }
 async function savePreferences(){
  setBusy(true);setError("");setMessage("");
  try{const updated=await request("/api/v1/account/notification-preferences",{method:"PUT",body:JSON.stringify(prefs)});setPrefs(updated);setMessage("Notification preferences saved.")}catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function removeSaved(matchId){setBusy(true);try{await request("/api/v1/account/saved-matches/"+matchId,{method:"DELETE"});setSaved(rows=>rows.filter(item=>item.match_id!==matchId))}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function exportAccount(){
  setBusy(true);setError("");
  try{const data=await request("/api/v1/account/export");const blob=new Blob([JSON.stringify(data,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="sports-predictor-account-export.json";a.click();URL.revokeObjectURL(url)}catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function deleteAccount(){
  if(!window.confirm("Permanently delete your account and personal workspace data? This cannot be undone."))return;
  const confirmation=window.prompt("Enter your password to confirm account deletion.");
  if(!confirmation)return;
  setBusy(true);setError("");
  try{await request("/api/v1/account",{method:"DELETE",body:JSON.stringify({password:confirmation})});setUser(null);setSaved([]);setPrefs(defaults);setMessage("Your account and personal workspace data were deleted.")}catch(e){setError(e.message)}finally{setBusy(false)}
 }
 async function logout(){
  setBusy(true);
  try{await request("/api/v1/auth/logout")}catch(e){if(e.status!==401){setError("Could not revoke this session. Check your connection and retry sign out.");setBusy(false);return}}
  setUser(null);setPrefs(defaults);setSaved([]);setBusy(false);setMessage("Signed out; the session is revoked or already expired.")
 }
 return <main className="platform-page account-page">
  <p className="eyebrow">YOUR WORKSPACE</p><h1>Account & preferences</h1>
  <p className="muted">Sign in to save matches, manage your alert preferences and keep personal workspace data separate from other accounts.</p>
  {error&&<p className="error">{error}</p>}{message&&<p className="notice success">{message}</p>}
  {!user?<section className="panel account-panel">
   <div className="platform-toolbar"><h3>{mode==="login"?"Welcome back":"Create your account"}</h3><div><button className={mode==="login"?"":"secondary"} onClick={()=>setMode("login")}>Sign in</button> <button className={mode==="register"?"":"secondary"} onClick={()=>setMode("register")}>Register</button></div></div>
   <form onSubmit={submit} className="account-form">
    <label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@example.com"/></label>
    <label>Password<input type="password" autoComplete={mode==="login"?"current-password":"new-password"} required minLength={mode==="login"?1:12} maxLength={128} value={password} onChange={e=>setPassword(e.target.value)} placeholder={mode==="login"?"Your password":"At least 12 characters"}/></label>
    {mode==="register"&&<p className="muted">Use at least 12 characters. Administrator access is granted only to addresses explicitly configured in the server's ADMIN_EMAILS allowlist.</p>}
    <button className="primary" disabled={busy}>{busy?"Please wait…":mode==="login"?"Sign in":"Create account"}</button>
   </form>
  </section>:<>
   <section className="panel"><div className="platform-toolbar"><div><span className="eyebrow">SIGNED IN</span><h3>{user.email}</h3></div><span className="role-chip">{user.role}</span></div><p className="muted">Your account is active. Saved matches and notification read status are scoped to this account.</p><button className="secondary" disabled={busy} onClick={logout}>Sign out</button></section>
   <section className="panel"><div className="platform-toolbar"><h3>Saved matches</h3><span>{saved.length} saved</span></div>{saved.length?saved.map(item=><article className="platform-row" key={item.match_id}><b>{item.home_team||"Home"} vs {item.away_team||"Away"}</b><span>{item.sport.toUpperCase()} · {new Date(item.scheduled_at).toLocaleString()}</span><small>{item.competition||"Competition not provided"} · {item.status}</small><button className="secondary" disabled={busy} onClick={()=>removeSaved(item.match_id)}>Remove</button></article>):<p className="muted">No saved matches yet. Use the Save match control on the Fixtures page.</p>}</section>
   <section className="panel"><h3>Notification preferences</h3><p className="muted">Choose which in-app alerts appear in your Operations inbox. Push notifications are not yet connected to APNs/FCM.</p>
    <div className="preference-list">
     {[[ "in_app_enabled","In-app notifications","Show notifications in this workspace"],["match_alerts","Match alerts","Updates for matches you have saved"],["probability_alerts","Probability movement","Material changes in forecast probabilities"],["lineup_alerts","Lineup updates","Team and player availability changes"],["completion_alerts","Match completion","Final results and post-match updates"]].map(([key,title,desc])=><label className="preference-row" key={key}><span><b>{title}</b><small>{desc}</small></span><input type="checkbox" checked={!!prefs[key]} onChange={e=>setPrefs(p=>({...p,[key]:e.target.checked}))}/></label>)}
    </div>
    <div className="preference-row disabled"><span><b>Mobile push delivery</b><small>Requires APNs/FCM configuration and device registration; not enabled yet.</small></span><input type="checkbox" checked={false} disabled readOnly/></div>
    <button className="primary" disabled={busy} onClick={savePreferences}>Save preferences</button>
   </section>
   <section className="panel"><h3>Account security</h3><ul><li>Passwords are stored as PBKDF2-SHA256 hashes, never in plaintext.</li><li>Browser sessions use HttpOnly cookies; session tokens are not readable by page JavaScript.</li><li>Sign-in attempts are throttled and security events are audited.</li><li>Signing out revokes the current session. Use sign out on shared devices.</li></ul><button className="secondary" disabled={busy} onClick={exportAccount}>Export my data</button> <button className="secondary" disabled={busy} onClick={deleteAccount}>Delete account and personal data</button></section>
  </>}
 </main>
}
