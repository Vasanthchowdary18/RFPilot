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
import { useNavigate } from "react-router-dom";
import { createReport, pollJob, uploadDocument } from "../api";

type Stage = "idle" | "uploading" | "ingesting" | "queuing" | "error";

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", padding: "40px 20px", maxWidth: 600, margin: "0 auto" },
  nav: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 40 },
  h1: { fontSize: 22, fontWeight: 700, margin: 0 },
  logout: { background: "none", border: "1px solid #e2e8f0", borderRadius: 6, padding: "6px 14px", cursor: "pointer" },
  drop: (over: boolean): React.CSSProperties => ({
    border: `2px dashed ${over ? "#6366f1" : "#cbd5e1"}`,
    borderRadius: 12, padding: 48, textAlign: "center", cursor: "pointer",
    background: over ? "#eef2ff" : "#fff", transition: "all 0.2s",
  }),
  icon: { fontSize: 40, marginBottom: 12 },
  hint: { color: "#64748b", fontSize: 14, marginTop: 8 },
  bar: { height: 8, background: "#e2e8f0", borderRadius: 4, margin: "24px 0", overflow: "hidden" },
  fill: (pct: number): React.CSSProperties => ({
    height: "100%", background: "#6366f1", borderRadius: 4,
    width: `${pct}%`, transition: "width 0.4s ease",
  }),
  status: { textAlign: "center", color: "#475569", fontSize: 15 },
  err: { background: "#fef2f2", border: "1px solid #fecaca", borderRadius: 8, padding: 16, color: "#b91c1c" },
  btn: {
    display: "block", width: "100%", marginTop: 24, padding: "14px 0",
    background: "#6366f1", color: "#fff", border: "none", borderRadius: 8,
    fontSize: 16, fontWeight: 600, cursor: "pointer",
  },
};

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

  function logout() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    nav("/auth");
  }

  async function processFile(file: File) {
    if (!file.name.endsWith(".pdf")) {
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
      setStatusMsg("Parsing and embedding chunks…");

      // Poll the job every 5 s until done or failed.
      let done = false;
      while (!done) {
        await new Promise((r) => setTimeout(r, 5000));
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
      setStage("error");
      setError((err as Error).message);
    }
  }

  return (
    <div style={s.page}>
      <nav style={s.nav}>
        <h1 style={s.h1}>RFPilot</h1>
        <button style={s.logout} onClick={logout}>Logout</button>
      </nav>

      {stage === "idle" || stage === "error" ? (
        <div
          style={s.drop(over)}
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
        >
          <div style={s.icon}>📄</div>
          <strong>Drop your RFP PDF here</strong>
          <p style={s.hint}>or click to browse — max 50 MB</p>
          <input ref={inputRef} type="file" accept=".pdf" style={{ display: "none" }} onChange={onFileChange} />
        </div>
      ) : (
        <div style={{ background: "#fff", borderRadius: 12, padding: 32, boxShadow: "0 2px 12px #0001" }}>
          <strong style={{ fontSize: 15 }}>📄 {fileName}</strong>
          <div style={s.bar}>
            <div style={s.fill(progress)} />
          </div>
          <p style={s.status}>{statusMsg}</p>
          {progress === 100 && (
            <button style={s.btn} onClick={generateReport} disabled={stage === "queuing"}>
              {stage === "queuing" ? "Queuing…" : "Generate Bid Analysis Report"}
            </button>
          )}
        </div>
      )}

      {error && (
        <div style={{ ...s.err, marginTop: 20 }}>
          <strong>Error:</strong> {error}
        </div>
      )}
    </div>
  );
}
