import {useEffect,useState} from "react";
import {inDemo} from "./demoSession";
import {request,authHeaders,apiFetch} from "./api";
const root="/api/v1/workspace";
type FileRow={id:string;name:string;category:string;pages?:{page:number;text:string}[]};
type Turn={question:string;answer:string;sources:{id:string;start:number;end:number;text:string}[]};
type Score={score:number;decision:string;findings:{area:string;weight:number;rating:string;reason:string;action:string;evidence:string}[]};

export function Library(){
 const [files,set]=useState<FileRow[]>([]);
 const [msg,note]=useState("");
 const [q,query]=useState("");
 async function refresh(term=""){
  try{set(await request<FileRow[]>(root+"/library?q="+encodeURIComponent(term)));note("")}
  catch(e){note((e as Error).message)}
 }
 useEffect(()=>{refresh()},[]);
 return <section className="intel"><h2>Company knowledge base</h2>
 <p>{inDemo()?"Add a text PDF up to 10 MB. Select it in a review to find supporting passages locally.":"Upload PDFs up to 10 MB. Only extracted text is stored. Select individual files in a report before sharing excerpts with the AI provider."}</p>
 <form onSubmit={async e=>{
 e.preventDefault();const form=e.currentTarget;const data=new FormData(form);
 note("Reading PDF…");
 try{const res=await apiFetch(root+"/library?category="+data.get("category"),{headers:authHeaders(),method:"POST",body:data});
 if(!res.ok)throw Error((await res.json()).error?.message||"Upload failed");
 form.reset();query("");await refresh()
 }catch(err){note((err as Error).message)}
 }}>
 <select name="category" aria-label="Document type"><option>Certificate</option><option>Resume</option><option>Proposal</option></select>
 <input required type="file" name="file" accept=".pdf"/><button>Upload PDF</button></form>
 <form onSubmit={e=>{e.preventDefault();refresh(q)}}><input value={q} placeholder="Search names or content" onChange={e=>query(e.target.value)}/><button>Search</button></form>
 <p role="status">{msg||(!files.length?"No matching documents":"Latest matches · "+files.length)}</p>
 {files.map(f=><article key={f.id}><small>{f.category}</small><h3>{f.name}</h3>
 {f.pages?.map(p=><p key={p.page}>Page {p.page} · {p.text}</p>)}
 <button onClick={async()=>{if(confirm("Delete "+f.name+" from your library?"))try{await request(root+"/library/"+f.id,{method:"DELETE"});await refresh(q)}catch(err){note((err as Error).message)}}}>Delete</button></article>)}</section>
}

export function Intelligence({id,open,revision}:{id:string;open:(page:number)=>void;revision:number}){
 const [prompt,setPrompt]=useState("");
 const [turns,chat]=useState<Turn[]>([]);
 const [files,set]=useState<FileRow[]>([]);
 const [score,result]=useState<Score>();
 const [msg,note]=useState("");
 const [busy,wait]=useState(false);
 const base=root+"/"+id;
 useEffect(()=>{request<FileRow[]>(root+"/library").then(set).catch(e=>note(e.message))},[]);
 useEffect(()=>{result(undefined)},[revision]);
 async function run(action:()=>Promise<void>){
  wait(true);note("Analyzing…");
  try{await action();note("")}catch(e){note((e as Error).message)}finally{wait(false)}
 }
 return <div className="intel">
 <h2>Ask this tender</h2><p>{inDemo()?"Search by question or keyword to see matching passages and their page numbers.":"Questions, the last exchange and relevant excerpts go to the configured model. Check the cited pages before relying on an answer."}</p>
 {turns.map((t,i)=><article key={i}><b>{t.question}</b><p style={{whiteSpace:"pre-wrap"}}>{t.answer}</p>
 {t.sources.map(s=><details key={s.id}><summary>[{s.id}] Pages {s.start}–{s.end}</summary><button onClick={()=>open(s.start)}>View PDF</button><p>{s.text}</p></details>)}</article>)}
 <form onSubmit={e=>{e.preventDefault();const form=e.currentTarget;const question=String(new FormData(form).get("question"));
 const last=turns[turns.length-1];
 run(async()=>{const reply=await request<Turn>(base+"/chat",{method:"POST",body:JSON.stringify({question,previous:last?(last.question+" "+last.answer).slice(0,900):""})});chat([...turns,{...reply,question}]);form.reset();setPrompt("")})}}>
 {turns.length===0&&<div className="starters">{["What are the eligibility requirements?","When is submission due?","List the mandatory documents."].map(q=><button key={q} type="button" disabled={busy} onClick={()=>setPrompt(q)}>{q}</button>)}</div>}
 <input value={prompt} onChange={e=>setPrompt(e.target.value)} required name="question" minLength={5} maxLength={400} placeholder="When is submission due?" disabled={busy}/><button disabled={busy}>{inDemo()?"Find evidence":"Ask AI"}</button>
 {turns.length>0&&<button disabled={busy} type="button" onClick={()=>chat([])}>Clear chat</button>}</form>
 <details><summary>{inDemo()?"Bid readiness · saved checks":"AI bid readiness & risks"}</summary>
 <p>{inDemo()?"Save your checks below. The score counts checks marked Met with a note. Select up to four files to see possible supporting passages.":"Uses the report, first 30 saved checks and up to two excerpts per selected file. Save changes below first. Select up to four files to send to the model."}</p>
 <form onChange={()=>result(undefined)} onSubmit={e=>{e.preventDefault();const selected=new FormData(e.currentTarget).getAll("file");
 if(selected.length>4)return note("Select at most four files.");
 run(async()=>result(await request<Score>(base+"/score",{method:"POST",body:JSON.stringify({files:selected})})))}}>
 <fieldset disabled={busy}>{files.length===0?"Add company PDFs in the dashboard library or use saved checks.":files.map(f=><label key={f.id}><input type="checkbox" name="file" value={f.id}/>{f.name}</label>)}</fieldset>
 <button disabled={busy}>Assess readiness</button></form>
 {score&&<article><h2>{score.score}/100 · {score.decision}</h2>
 <p>Evidence coverage, not a win probability. Supported earns full weight, partial earns half. Unknowns and gaps earn zero. Mandatory gaps block a bid.</p>
 {score.findings.map(f=><div key={f.area}><b>{f.area} · {f.weight} pts · {f.rating}</b><p>{f.reason}</p>{f.evidence&&<blockquote>{f.evidence}</blockquote>}<p>Next step · {f.action}</p></div>)}</article>}</details>
 <p role="status">{msg}</p></div>
}

type EventRow={agent:string;model:string;input:number;output:number;ms:number;usd:number|null;ok:boolean;export:string;at:string};
export function Usage(){
 const [data,set]=useState<{configured:boolean;events:EventRow[]}>();
 const [err,error]=useState("");
 useEffect(()=>{const load=()=>request<NonNullable<typeof data>>(root+"/usage").then(v=>{set(v);error("")}).catch(e=>error(e.message));load();const timer=setInterval(load,15000);return()=>clearInterval(timer)},[]);
 if(err||!data)return <p>{err||"Loading…"}</p>;
 const rows=data.events;
 return <section className="intel"><h2>{inDemo()?"AI activity · illustrative data":"AI activity"}</h2>
 <p>Langfuse · {data.configured?"Configured · check delivery below":"Off · local metrics only"}</p>
 <p>Latest {rows.length} calls · {rows.reduce((s,r)=>s+r.input+r.output,0).toLocaleString()} tokens · {rows.filter(r=>!r.ok).length} failed</p>
 <p>Cost is estimated using configured model rates. A dash means pricing or usage is unavailable.</p>
 <div style={{overflowX:"auto"}}><table><thead><tr>{["Agent","Model","In / Out","Latency","USD","Export","Time"].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>
 {rows.map((r,i)=><tr key={i}><td>{r.agent} {!r.ok&&"Failed"}</td><td>{r.model}</td><td>{r.input} / {r.output}</td><td>{r.ms} ms</td><td>{r.usd?.toFixed(6)??"—"}</td><td>{r.export}</td><td>{new Date(r.at).toLocaleString()}</td></tr>)}
 </tbody></table></div></section>
}
