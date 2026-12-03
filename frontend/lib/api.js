"use client";
export const API_BASE=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
function storeTokens(data){
 if(typeof window==="undefined")return;
 if(data?.access_token)sessionStorage.setItem("sports_access_token",data.access_token);
 if(data?.refresh_token)sessionStorage.setItem("sports_refresh_token",data.refresh_token);
}
function clearTokens(){
 if(typeof window==="undefined")return;
 sessionStorage.removeItem("sports_access_token");
 sessionStorage.removeItem("sports_refresh_token");
}
export async function apiFetch(path,options={}){
 if(typeof window==="undefined")throw new Error("API calls are only available in the browser");
 const send=()=>{const headers=new Headers(options.headers||{});const token=sessionStorage.getItem("sports_access_token");if(token)headers.set("Authorization","Bearer "+token);return fetch(API_BASE+path,{...options,headers,cache:options.cache||"no-store"})};
 let response=await send();
 if(response.status===401&&!path.includes("/auth/refresh")){
  const refreshToken=sessionStorage.getItem("sports_refresh_token");
  if(refreshToken){
   try{
    const refreshed=await fetch(API_BASE+"/api/v1/auth/refresh",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({refresh_token:refreshToken})});
    if(refreshed.ok){storeTokens(await refreshed.json());response=await send()}
    else{clearTokens();window.dispatchEvent(new Event("sports-auth-expired"))}
   }catch{clearTokens();window.dispatchEvent(new Event("sports-auth-expired"))}
  }
 }
 return response;
}
export function saveAuthTokens(data){storeTokens(data)}
export function clearAuthTokens(){clearTokens()}
