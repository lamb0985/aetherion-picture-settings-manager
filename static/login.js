"use strict";
const form=document.getElementById("loginForm");
const error=document.getElementById("loginError");
const submit=document.getElementById("loginSubmit");
form.addEventListener("submit",async event=>{
  event.preventDefault();
  error.hidden=true;
  submit.disabled=true;
  try{
    const response=await fetch("/api/login",{
      method:"POST",credentials:"same-origin",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({username:form.elements.username.value,password:form.elements.password.value})
    });
    if(!response.ok){
      const result=await response.json();
      throw Error(result.error||"Sign in failed");
    }
    location.replace("/");
  }catch(err){
    error.textContent=err.message;
    error.hidden=false;
    form.elements.password.value="";
    form.elements.password.focus();
    submit.disabled=false;
  }
});
