"use client";
import Link from "next/link";
import {createContext,useContext,useEffect,useState} from "react";
import {API_BASE,apiFetch,saveAuthTokens,clearAuthTokens} from "../lib/api";

const AuthContext=createContext(null);
export function AuthProvider({children}){
 const [user,setUser]=useState(null),[loading,setLoading]=useState(true);
 async function refreshUser(){
  try{const response=await apiFetch("/api/v1/auth/me");if(!response.ok)throw Error("not authenticated");setUser(await response.json())}
  catch{setUser(null)}finally{setLoading(false)}
 }
 useEffect(()=>{
  const expired=()=>{clearAuthTokens();setUser(null);setLoading(false)};
  window.addEventListener("sports-auth-expired",expired);
  if(sessionStorage.getItem("sports_access_token"))refreshUser();else setLoading(false);
  return()=>window.removeEventListener("sports-auth-expired",expired);
 },[]);
 async function authenticate(endpoint,payload){
  const response=await fetch(API_BASE+endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const data=await response.json();if(!response.ok)throw Error(data.detail||"Authentication failed");
  saveAuthTokens(data);setUser(data.user);return data;
 }
 async function login(email,password){return authenticate("/api/v1/auth/login",{email,password})}
 async function register(email,display_name,password){return authenticate("/api/v1/auth/register",{email,display_name,password})}
 async function logout(){
  const refresh_token=sessionStorage.getItem("sports_refresh_token");
  try{await apiFetch("/api/v1/auth/logout",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({refresh_token})})}
  finally{clearAuthTokens();setUser(null)}
 }
 return <AuthContext.Provider value={{user,loading,login,register,logout,refreshUser}}>{children}</AuthContext.Provider>;
}
export function useAuth(){const value=useContext(AuthContext);if(!value)throw new Error("useAuth must be used inside AuthProvider");return value}
export function AuthGate({role,children}){
 const {user,loading}=useAuth();
 if(loading)return <main className="platform-page"><section className="panel">Checking your account…</section></main>;
 if(!user)return <main className="platform-page"><section className="panel auth-gate"><p className="eyebrow">ACCOUNT REQUIRED</p><h2>Sign in to continue</h2><p className="muted">This area requires an authenticated account.</p><div className="platform-toolbar"><Link className="auth-link" href="/login">Sign in</Link><Link className="auth-link secondary" href="/register">Create account</Link></div></section></main>;
 if(role==="admin"&&user.role!=="admin")return <main className="platform-page"><section className="panel auth-gate"><p className="eyebrow">ADMIN ACCESS</p><h2>Administrator role required</h2><p className="muted">Your account can use public match and research features, but model governance and operations require an administrator.</p></section></main>;
 return children;
}
export function AuthNav(){
 const {user,loading,logout}=useAuth();
 return <div className="auth-nav">{loading?null:user?<><span>{user.display_name} · {user.role}</span><button onClick={logout}>Sign out</button></>:<><Link href="/login">Sign in</Link><Link href="/register">Create account</Link></>}</div>;
}
