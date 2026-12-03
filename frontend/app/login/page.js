"use client";
import Link from "next/link";
import {useState} from "react";
import {useRouter} from "next/navigation";
import {useAuth} from "../../components/AuthProvider";
export default function Login(){
 const {login}=useAuth(),router=useRouter();
 const [email,setEmail]=useState(""),[password,setPassword]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 async function submit(event){event.preventDefault();setBusy(true);setError("");try{await login(email,password);router.replace("/")}catch(e){setError(e.message)}finally{setBusy(false)}}
 return <main className="platform-page auth-page"><section className="panel auth-card"><p className="eyebrow">SPORTS PREDICTOR AI</p><h1>Welcome back</h1><p className="muted">Sign in to access model governance, evidence review and your notifications.</p><form onSubmit={submit}><label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Password<input type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/></label>{error&&<p className="error">{error}</p>}<button disabled={busy}>{busy?"Signing in…":"Sign in"}</button></form><p className="auth-switch">New here? <Link href="/register">Create an account</Link></p></section></main>
}
