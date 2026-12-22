import { Link } from "react-router-dom";

export type Bid = {name:string;report_id:string;status:string;created_at:string};
export const labels:Record<string,string>={pending_review:"Ready for review",approved:"Approved",running:"Analyzing",queued:"Queued",failed:"Failed"};
const colors=["#6354da","#0b9981","#4896e5","#abb8cb","#dc7054"];
const paths=["M5 3h10l4 4v14H5zM9 11h6M9 15h5","M12 7v5l4 2M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0","m5 12 4 4L19 6","M12 8v5m0 3v1M12 3 2 21h20z"];

export default function Portfolio({rows,filter,select}:{rows:Bid[];filter:string;select:(value:string)=>void}){
 const count=(k:string)=>rows.filter(b=>!k||k===b.status).length;
 const next=rows.find(b=>b.status==="pending_review")||rows[0];
 const segments=Object.keys(labels).map((status,i)=>({status,total:count(status),color:colors[i]}));
 let angle=0;
 const gradient=segments.map(s=>{
   const start=angle;
   angle+=s.total*360/(rows.length||1);
   return s.color+" "+start+"deg "+angle+"deg";
 }).join(",");
 return <>
 <div className="metrics">{["","pending_review","approved","failed"].map((k,i)=>
 <button key={k} aria-pressed={k===filter} onClick={()=>select(filter===k?"":k)}>
 <span className="metricIcon"><svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round"><path d={paths[i]}/></svg></span>
 <b>{count(k)}</b><span>{labels[k]||"All bids"}</span></button>)}</div>
 <div className="split">
 <div className="spotlight">
 <small>{next?"CONTINUE WORKING":"GET STARTED"}</small>
 <h2>{next?next.name:"Review your first tender"}</h2>
 <p>{next?labels[next.status]+" · "+new Date(next.created_at).toLocaleDateString(undefined,{day:"numeric",month:"short",year:"numeric"}):"Upload a PDF to check requirements, find deadlines and review evidence."}</p>
 <Link to={next?"/report/"+next.report_id:"/upload"}>{next?"Open analysis":"Upload PDF"}　→</Link>
 </div>
 <div className="distribution"><h2>Bid pipeline</h2>
 <div className="pieLayout"><div className="pie" style={{background:rows.length?"conic-gradient("+gradient+")":"#edf0f6"}}><b>{rows.length}<small>BIDS</small></b></div>
 <div>{segments.map(s=><button key={s.status} onClick={()=>select(filter===s.status?"":s.status)}><i style={{background:s.color}}/>{labels[s.status]}<b>{s.total}</b></button>)}</div></div>
 </div></div></>
}
