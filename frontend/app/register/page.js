"use client";
import Link from "next/link";
import {useState} from "react";
import {useRouter} from "next/navigation";
import {useAuth} from "../../components/AuthProvider";
export default function Register(){
 const {register}=useAuth(),router=useRouter();
 const [email,setEmail]=useState(""),[name,setName]=useState(""),[password,setPassword]=useState(""),[confirm,setConfirm]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 async function submit(event){event.preventDefault();if(password!==confirm){setError("Passwords do not match");return}setBusy(true);setError("");try{await register(email,name,password);router.replace("/")}catch(e){setError(e.message)}finally{setBusy(false)}}
 return <main className="platform-page auth-page"><section className="panel auth-card"><p className="eyebrow">SPORTS PREDICTOR AI</p><h1>Create your account</h1><p className="muted">Your match forecasts and research data are shared product data. Notification read state is private to your account.</p><form onSubmit={submit}><label>Display name<input autoComplete="name" required minLength={2} maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label><label>Email address<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label><label>Password<input type="password" autoComplete="new-password" required minLength={12} maxLength={256} value={password} onChange={e=>setPassword(e.target.value)}/><small>Use at least 12 characters.</small></label><label>Confirm password<input type="password" autoComplete="new-password" required value={confirm} onChange={e=>setConfirm(e.target.value)}/></label>{error&&<p className="error">{error}</p>}<button disabled={busy}>{busy?"Creating account…":"Create account"}</button></form><p className="auth-switch">Already registered? <Link href="/login">Sign in</Link></p></section></main>
}
