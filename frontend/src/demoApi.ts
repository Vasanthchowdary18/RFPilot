import samples from "./sampleBids.json";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";

// No credentials, requests to the application API or persistent visitor documents.
type DocumentData = {name:string; pages:string[]; file?:File; buyer?:string};
type Check = {requirement:string; page:number; mandatory:boolean; result:string; note:string};
type Review = {checks:Check[]; revision:number};
const documents = new Map<string,DocumentData>();
const library = new Map<string,DocumentData & {category:string}>();
let profile = {turnover_usd:2500000, headcount:80, certifications:["ISO 27001"],
  tech_skills:["Service management","Cloud migration"],past_projects:["Five years of service desk support"]};
const json = (value:unknown) => Response.json(value);
const error = (message:string,status=400) => Response.json({error:{message}},{status});
const areas = ["Eligibility","Technical scope","Dates and documents","Risks"];
const patterns = [/eligib|certif|experience|qualification|turnover|registered/i,
  /technical|deliver|supply|implement|migrate|install|scope|service level/i,
  /deadline|submission|due date|closing|mandatory documents|proposal due/i,
  /penalt|liabilit|risk|damages|warranty|service credit|termination/i];

async function readPdf(file:File) {
  if(!file || file.size>10000000) throw Error("Choose a PDF under 10 MB.");
  const pdfjs=await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc=worker;
  const task=pdfjs.getDocument({data:await file.arrayBuffer(),isEvalSupported:false});
  try {
    const pdf=await task.promise;
    if(pdf.numPages>150) throw Error("The demo supports up to 150 pages.");
    const pages:string[]=[];
    for(let n=1;n<=pdf.numPages;n++){
      const page=await pdf.getPage(n);
      const text=await page.getTextContent();
      pages.push(text.items.map(i=>"str" in i?i.str:"").join(" ").replace(/\s+/g," ").trim());
      page.cleanup();
    }
    if(!pages.some(Boolean)) throw Error("Use a PDF with selectable text.");
    return {pages,name:file.name,file};
  } finally {await task.destroy()}
}

function passages(doc:DocumentData) {
  return doc.pages.flatMap((page,i)=>(page.match(/.{1,700}(?:\s|$)|.{1,700}/g)||[]).map((text,j)=>({
    chunk_id:i+"-"+j,page_start:i+1,page_end:i+1,text:text.trim()
  })));
}

function search(doc:DocumentData,query:string){
  const terms=[...new Set(query.toLowerCase().match(/[a-z0-9]{3,}/g)||[])]
    .filter(t=>!["are","the","and","what","when","how","for","does","list","required","this","which"].includes(t));
  return passages(doc).map(source=>{
    const text=source.text.toLowerCase();
    let score=terms.reduce((n,t)=>n+Number(text.includes(t)),0);
    if(/eligib/i.test(query)&&patterns[0].test(text))score+=2;
    if(/deadline|submission|due date/i.test(query)&&patterns[2].test(text))score+=2;
    return {source,score};
  }).filter(x=>x.score).sort((a,b)=>b.score-a.score).slice(0,5).map(x=>x.source);
}

function analyse(id:string,doc:DocumentData,approved=false){
  const all=passages(doc);
  const selected=patterns.map(re=>all.filter(s=>re.test(s.text)).slice(0,3));
  const sections=selected.map(items=>items.map(s=>
    s.text.replace(/[\[\]*_<>#]/g,"")+" (p. "+s.page_start+")").join("\n\n")||"No matching passage found. Check the source PDF.");
  const sources=Array.from(new Set([...selected.flat(),...all.slice(0,4)]));
  const checks:Check[]=sources.filter(s=>/must|shall|require|mandatory|supply/i.test(s.text)).slice(0,6).map(s=>({
    requirement:s.text,page:s.page_start,mandatory:/must|shall|mandatory/i.test(s.text),
    result:"Review",note:""
  }));
  if(id==="transit") Object.assign(checks[0],{result:"Gap",note:"Five years documented against a ten-year requirement."});
  if(approved) checks.forEach(c=>Object.assign(c,{result:"Met",note:"Verified in the sample review."}));
  return {name:doc.name,report_id:id,doc_id:id,created_at:new Date().toISOString(),
    status:approved?"approved":"pending_review",critic_iterations:0,
    eligibility_section:sections[0],technical_section:sections[1],dates_section:sections[2],risk_section:sections[3],
    report_md:"# "+(doc.buyer||"Tender analysis")+"\n\n"+(id==="transit"?"**Review required.** The sample bidder has five years of experience. The tender requires ten.\n\n":"")+
      areas.map((a,i)=>"## "+a+"\n\n"+sections[i]).join("\n\n"),
    citations:sources.map(s=>s.chunk_id), sources, review:{checks,revision:0} as Review};
}
const reports=new Map<string,ReturnType<typeof analyse>>();
for(const sample of samples.slice(0,2)){
  documents.set(sample.key,sample);
  reports.set(sample.key,analyse(sample.key,sample,sample.key==="campus"));
}
library.set("example",{name:"Company credentials.pdf",category:"Certificate",pages:["ISO 27001 certified. Five years of service desk experience."]});

export async function demoRequest(path:string,options:RequestInit):Promise<Response>{
  const url=new URL(path,location.origin);
  const [route,id,action]=url.pathname.slice("/api/v1/".length).split("/");
  const body=typeof options.body==="string"?JSON.parse(options.body):{};
  const method=options.method||"GET";
  if(route==="me"){
    if(method==="PUT")profile=body;
    return json(profile);
  }
  if(options.body instanceof FormData){
    try{
      const doc=await readPdf(options.body.get("file") as File);
      const key=crypto.randomUUID();
      if(route==="workspace"){
        library.set(key,{...doc,category:url.searchParams.get("category")||"Proposal"});
        return json({id:key});
      }
      documents.set(key,doc);
      return json({doc_id:key,job_id:key});
    }catch(e){return error((e as Error).message)}
  }
  if(route==="workspace"&&id==="library"){
    if(method==="DELETE")return json({deleted:library.delete(action)});
    const term=(url.searchParams.get("q")||"").trim().toLowerCase();
    return json([...library].map(([key,d])=>({id:key,name:d.name,category:d.category,
      pages:term?d.pages.map((text,i)=>({text,page:i+1})).filter(p=>p.text.toLowerCase().includes(term)).slice(0,2):[]
    })).filter(d=>d.name.toLowerCase().includes(term)||d.pages.length));
  }
  if(route==="workspace"&&id==="usage")return json({configured:false,events:
    ["Writer","Critic","Risk","Dates","Technical","Eligibility"].map((agent,i)=>({
      agent,model:"Sample run",input:1500+i*100,output:400+i*20,ms:1200+i*30,ok:true,usd:null,export:"Off",at:new Date().toISOString()
    }))});
  if(route==="reports"&&!id&&method==="GET")return json([...reports.values()].reverse().map(
    ({name,report_id,status,created_at})=>({name,report_id,status,created_at})));
  const key=id||body.doc_id;
  const doc=documents.get(key);
  if(!doc)return error("Demo session reset. Choose a sample from the dashboard.",404);
  if(route==="jobs")return json({status:"done",chunk_count:passages(doc).length});
  if(route==="ask")return json({chunks:search(doc,body.question)});
  if(route==="reports"&&!id){
    if(!reports.has(key))reports.set(key,analyse(key,doc));
    return json({report_id:key,status:"pending_review"});
  }
  const report=reports.get(key);
  if(!report)return error("Report unavailable",404);
  if(action==="pdf")return doc.file?new Response(doc.file,{headers:{"Content-Type":"application/pdf"}}):fetch("/samples/"+id+".pdf");
  if(action==="stream")return new Response("event: done\ndata: "+JSON.stringify({status:report.status,stage:"done"})+"\n\n",{headers:{"Content-Type":"text/event-stream"}});
  if(action==="evidence"){
    if(method==="PUT"){
      if(report.status==="approved"||report.review.revision!==body.revision)return error("Review locked or changed.",409);
      report.review={checks:body.checks,revision:body.revision+1};
    }
    return json({...report.review,sources:report.sources});
  }
  if(action==="approve")report.status="approved";
  if(action==="chat"){
    const sources=search(doc,body.question).slice(0,3).map((s,i)=>({id:String(i+1),start:s.page_start,end:s.page_end,text:s.text}));
    return json({sources,answer:sources.length?sources.map(s=>s.text+" ["+s.id+"]").join("\n\n"):"No matching evidence found. Try a term from the tender."});
  }
  if(action==="score"){
    const rows=report.review.checks;
    const findings=rows.map(r=>({
      area:r.requirement.slice(0,80),weight:Math.round(100/rows.length),rating:r.result,reason:r.note||"Awaiting verification",
      evidence:(body.files as string[]).flatMap(f=>{const d=library.get(f);return d?search(d,r.requirement):[]})[0]?.text||"",
      action:r.result==="Met"?"Keep supporting evidence.":"Verify against the company profile."
    }));
    const met=rows.filter(r=>r.result==="Met"&&r.note.trim()).length;
    return json({findings,score:Math.round(100*met/(rows.length||1)),decision:rows.some(r=>r.mandatory&&r.result==="Gap")?"No bid · mandatory gap":rows.length&&met===rows.length?"Ready for review":"Review needed"});
  }
  return json(report);
}
