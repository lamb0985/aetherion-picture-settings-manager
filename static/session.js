"use strict";
window.apsmFetch=async (url,options)=>{
  const response=await fetch(url,options);
  if(response.status===401){
    location.replace("/login");
    throw Error("Sign in required");
  }
  return response;
};
const logout=document.getElementById("logout");
if(logout){
  logout.addEventListener("click",async ()=>{
    logout.disabled=true;
    const error=document.getElementById("logoutError");
    error.hidden=true;
    try{
      const response=await window.apsmFetch("/api/logout",{
        method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
      });
      if(!response.ok)throw Error("Logout failed");
      window.apsmDetachMirror?.();
      location.replace("/login");
    }catch(err){
      error.textContent=err.message;
      error.hidden=false;
      logout.disabled=false;
    }
  });
}
