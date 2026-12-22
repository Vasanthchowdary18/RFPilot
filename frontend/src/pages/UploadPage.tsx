/**
 * Upload page — user picks an RFP PDF, watches ingestion progress, then
 * clicks "Generate Report" to kick off the agent pipeline.
 *
 * Flow:
 *   pick file → POST /documents (202 + job_id)
 *     → poll GET /jobs/{job_id} every 5 s until status=done
 *       → POST /reports (202 + report_id)
 *         → navigate to /report/{report_id}
 */

import { ChangeEvent, DragEvent, useRef, useState } from "react";
import DocumentTools from "../DocumentTools";
import {inDemo} from "../demoSession";
import { useNavigate } from "react-router-dom";
import { createReport, pollJob, uploadDocument } from "../api";

type Stage = "idle" | "uploading" | "ingesting" | "queuing" | "error";

import {Frame,Tracker} from "../Frame";
export default function UploadPage() {
  const nav = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [stage, setStage] = useState<Stage>("idle");
  const [over, setOver] = useState(false);
  const [fileName, setFileName] = useState("");
  const [progress, setProgress] = useState(0);
  const [statusMsg, setStatusMsg] = useState("");
  const [docId, setDocId] = useState("");
  const [error, setError] = useState("");

  async function processFile(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF files are supported.");
      return;
    }
    setError("");
    setFileName(file.name);
    setStage("uploading");
    setProgress(10);
    setStatusMsg("Uploading…");

    try {
      const { doc_id, job_id } = await uploadDocument(file);
      setDocId(doc_id);
      setProgress(30);
      setStage("ingesting");
      setStatusMsg(inDemo()?"Indexing local passages…":"Parsing and embedding chunks…");

      // Poll the job every 5 s until done or failed.
      let done = false;
      while (!done) {
        await new Promise((r) => setTimeout(r, inDemo()?350:5000));
        const job = await pollJob(job_id);
        if (job.status === "done") {
          setProgress(90);
          setStatusMsg(`Done — ${job.chunk_count ?? "?"} chunks indexed.`);
          done = true;
        } else if (job.status === "failed") {
          throw new Error(job.error ?? "Ingestion failed");
        } else {
          // Still running — bump progress bar slightly to show activity.
          setProgress((p) => Math.min(p + 5, 85));
        }
      }

      setProgress(100);
    } catch (err) {
      setStage("error");
      setError((err as Error).message);
    }
  }

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) processFile(file);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    const file = e.dataTransfer.files[0];
    if (file) processFile(file);
  }

  async function generateReport() {
    if (!docId) return;
    setStage("queuing");
    setStatusMsg("Queueing report generation…");
    try {
      const { report_id } = await createReport(docId);
      nav(`/report/${report_id}`);
    } catch (err) {
      setStage("ingesting");
      setError((err as Error).message);
    }
  }

  return (
    <Frame title="New tender">
      <p className="eyebrow">DOCUMENT INTAKE</p><h1>Upload a tender</h1>
      <p className="lead">Start with the tender PDF. Review the extracted text before generating a bid report.</p>
      {stage==="idle"||stage==="error"?<section className="intake">
      {inDemo()&&<p>Try a text PDF up to 10 MB or <button onClick={async()=>{
        try {
          const response=await fetch("/samples/cloud.pdf");
          if(!response.ok) throw Error();
          await processFile(new File([await response.blob()],"Cloud migration.pdf",{type:"application/pdf"}));
        } catch {setError("Unable to load the sample PDF. Please try again.")}
      }}>Use sample PDF</button></p>}
      <button className={"drop "+(over?"over":"")} onClick={()=>inputRef.current?.click()} onDragOver={e=>{e.preventDefault();setOver(true)}} onDragLeave={()=>setOver(false)} onDrop={onDrop}>
      <svg width="70" height="70" viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="2.6"><rect width="64" height="64" rx="19" fill="#dbf6ee" stroke="none"/><path d="M18 43v6h28v-6M32 40V16m-10 10 10-10 10 10"/></svg>
      <b>Drop your tender PDF here</b><span>PDF files up to {inDemo()?10:50} MB</span><strong className="primary">Browse files</strong></button>
      <input ref={inputRef} type="file" accept=".pdf" hidden onChange={onFileChange}/>
      <div className="steps"><b>01 / Upload</b><b>02 / Index passages</b><b>03 / Review analysis</b></div></section>:
      <section className="intake"><div className="file"><small>PDF</small><b>{fileName}</b></div>
      <Tracker active={progress===100?2:stage==="uploading"?0:1} steps={["Upload document","Extract and index passages"]} label={statusMsg}/>
      {progress===100&&<button className="primary" onClick={generateReport} disabled={stage==="queuing"}>{stage==="queuing"?"Preparing report...":"Generate bid analysis"}</button>}</section>}
      {error&&<p role="alert" className="notice">{error}</p>}
      {progress===100&&<DocumentTools docId={docId}/>}
    </Frame>
  );
}
