import {useState,FormEvent} from "react";
import {useNavigate} from "react-router-dom";
import {login,signup} from "../api";
import {Brand} from "../Frame";
import {clearDemo} from "../demoSession";

const demoEmail="demo@rfpilot.example", demoPassword="Explore123!";

const demoOnly = import.meta.env.MODE === "portfolio";
export default function AuthPage(){
 const nav=useNavigate();
 const [create,mode]=useState(false),[visible,show]=useState(demoOnly),[busy,wait]=useState(false);
 const [error,note]=useState(location.search.includes("expired=1")?"Your session ended. Sign in again to continue.":"");
 async function submit(e:FormEvent<HTMLFormElement>){
  e.preventDefault();if(busy)return;
  const data=new FormData(e.currentTarget);
  const email=String(data.get("email")).trim(),password=String(data.get("password")),name=String(data.get("name")).trim();
  if(demoOnly || email.toLowerCase()===demoEmail){
   if(create)return note("This address is reserved for the demo.");
   if(email.toLowerCase()!==demoEmail || password!==demoPassword)return note("Use the demo email and password shown below.");
   nav("/demo");
   return;
  }
  if(create&&!name)return note("Enter your name.");
  if(create&&password!==data.get("confirm"))return note("Passwords do not match. Please check both fields.");
  wait(true);note("");
  try{
   const tokens=create?await signup(email,password,name,""):await login(email,password);
   clearDemo();
   localStorage.setItem("refresh_token",tokens.refresh_token);
   localStorage.setItem("access_token",tokens.access_token);
   nav("/dashboard",{replace:true});
  }catch(err){note(err instanceof TypeError?"Cannot reach RFPilot. Check that the backend is running.":(err as Error).message)}
  finally{wait(false)}
 }
 return <main className="entry"><section><Brand/><div><small>BID INTELLIGENCE</small><h1>Know the tender.<br/><em>Plan your bid.</em></h1>
 <p>Check eligibility, trace requirements to the original PDF and review risks with your team.</p>
 <div className="sample"><small>REVIEW WORKFLOW</small>{["Index the tender","Verify the evidence","Decide whether to bid"].map((s,i)=><div key={s}><span>0{i+1}</span>{s}<b>↗</b></div>)}</div></div></section>
 <form onSubmit={submit}><small>{demoOnly?"INTERACTIVE DEMO":"RFPILOT WORKSPACE"}</small><h1>{demoOnly?"Explore RFPilot":create?"Create your account":"Welcome back"}</h1>
 <p>{demoOnly?"Explore a sample bid without creating an account.":create?"Start reviewing your first tender.":"Sign in to continue reviewing your bids."}</p>
 {create&&<label>Full name<input required name="name" autoComplete="name" placeholder="Your name"/></label>}
 <label>Email address<input name="email" type="email" defaultValue={demoOnly?demoEmail:""} readOnly={demoOnly} required autoComplete={demoOnly?"off":"username"} placeholder="you@company.com"/></label>
 <label>Password<div className="pass"><input key={String(create)} name="password" defaultValue={demoOnly?demoPassword:""} readOnly={demoOnly} required minLength={create?8:1} type={visible?"text":"password"} autoComplete={demoOnly?"off":create?"new-password":"current-password"} placeholder={create?"At least 8 characters":"Enter your password"}/><button type="button" onClick={()=>show(!visible)}>{visible?"Hide":"Show"}</button></div></label>
 {create&&<label>Confirm password<input name="confirm" required type={visible?"text":"password"} autoComplete="new-password"/></label>}
 {error&&<div className="notice" role="alert">{error}</div>}
 <button className="primary" disabled={busy}>{busy?"Please wait…":demoOnly?"Try demo →":create?"Create account →":"Sign in →"}</button>
 {demoOnly&&<p>Explore the dashboard, upload a text PDF and review a bid. Demo data resets on refresh or exit.</p>}
 {!demoOnly&&<p>{create?"Already registered?":"New to RFPilot?"} <button type="button" disabled={busy} onClick={()=>{mode(!create);note("");show(false)}}>{create?"Sign in":"Create account"}</button></p>}
 {!create&&!demoOnly&&<div className="guestCard">
 <small>INTERACTIVE DEMO</small>
 <dl><dt>Email</dt><dd>{demoEmail}</dd><dt>Password</dt><dd>{demoPassword}</dd></dl>
 <button type="button" disabled={busy} onClick={()=>nav("/demo")}>Try demo →</button>
 <span>Try the full workspace with sample bids. Changes reset on refresh or exit.</span>
 </div>}
 </form></main>
}
