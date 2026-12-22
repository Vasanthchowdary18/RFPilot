import {Link} from "react-router-dom";
import {inDemo,exitDemo} from "./demoSession";
import {useEffect,useState,ReactNode} from "react";

export const views=["Overview","All bids","Knowledge base","AI activity"];
export function Brand(){return <div className="brand"><svg width="37" height="37" viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="12" fill="#c3baff"/><path d="M8 18 32 8 22 32l-3-10-11-4Z" fill="#123244"/><path d="M19 22 32 8" stroke="#c3baff" strokeWidth="2"/></svg>RFPilot</div>}
export function Frame({title,children}:{title:string;children:ReactNode}){
return <div className="shell demo"><aside><Brand/><small>WORKSPACE</small>
{views.map((v,i)=><Link key={v} aria-current={title===v?"page":undefined} to={"/dashboard?view="+i}><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round"><path d={["M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z","M5 3h10l4 4v14H5zM8 10h8M8 14h8M8 18h5","M3 5h7l2 3h9v12H3zM3 11h18","M2 12h5l3-8 4 16 3-8h5"][i]}/></svg>{v}</Link>)}
<Link className="add" to="/upload">＋ New tender</Link>
<button className="exit" onClick={()=>{if(inDemo())return exitDemo();localStorage.removeItem("access_token");localStorage.removeItem("refresh_token");location.assign("/auth")}}>{inDemo()?"↪ Exit demo":"↪ Sign out"}</button></aside>
<main className="desk"><header><span>Workspace　/　<b>{title}</b></span><Link to={title==="New tender"?"/dashboard?view=1":"/upload"}>{title==="New tender"?"View bids":"＋ New tender"}</Link></header>
{inDemo()&&<p className="demoInfo"><b>Demo workspace</b> · Sample bids and browser-only PDF search. Analysis uses text matching. Changes reset on refresh or exit.</p>}
{children}</main></div>
}
export function Tracker({steps,active,label}:{steps:string[];active:number;label:string}){
const [elapsed,tick]=useState(0);
const finished=active>=steps.length;
useEffect(()=>{if(finished)return;const start=Date.now();const t=setInterval(()=>tick(Math.floor((Date.now()-start)/1000)),1000);return()=>clearInterval(t)},[finished]);
return <div className="tracker"><div className="stageRail" aria-hidden="true">{steps.map((t,i)=><span key={t} className={i<active?"complete":i===active?"processing":""}/>)}</div><div className="scan"><svg viewBox="0 0 160 160" width="155" aria-hidden="true"><circle cx="80" cy="80" r="72" stroke="#bae7dd" strokeDasharray="3 5" fill="none"/><rect x="41" y="26" width="78" height="108" rx="10" fill="white" stroke="#bad6d5"/><path d="M56 49h26M56 65h47M56 79h47M56 93h38M56 107h24" stroke="#83b7b1" strokeWidth="5" strokeLinecap="round"/>{finished?<path d="M82 110l12 12 25-33" stroke="#128264" fill="none" strokeWidth="8"/>:<path className="beam" d="M25 40h110" stroke="#02ae87" strokeWidth="4"/>}</svg>
<b>{finished?"Complete":Math.floor(elapsed/60)+":"+String(elapsed%60).padStart(2,"0")+" elapsed"}</b></div>
<div><small>{finished?"READY":"STEP "+(active+1)+" OF "+steps.length}</small><h2 role="status">{label}</h2>
{steps.map((step,i)=><div className={"phase "+(i<active?"past":i===active?"current":"")} key={step}><i>{i<active?"✓":i+1}</i>{step}</div>)}</div></div>
}
