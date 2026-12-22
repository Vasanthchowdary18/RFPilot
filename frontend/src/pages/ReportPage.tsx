/**
 * Report page — connects to the SSE stream to show live progress while the
 * LangGraph agent team runs, then displays the final markdown report and
 * lets the user approve it (human-in-the-loop).
 *
 * SSE stream: GET /api/v1/reports/{id}/stream
 *   event: status → update status badge
 *   event: done   → fetch full report and show it
 */

import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import DocumentTools from "../DocumentTools";
import Review, { download } from "../Review";
import ReactMarkdown from "react-markdown";
import {
  request,
  approveReport,
  getReport,
  streamReportProgress,
} from "../api";

type Status =
  | "queued"
  | "running"
  | "pending_review"
  | "approved"
  | "failed"
  | string;

import {Frame,Tracker} from "../Frame";
export default function ReportPage() {
  const { reportId } = useParams<{ reportId: string }>();
  const [tab,setTab]=useState("Report");
  const cleanupRef = useRef<(() => void) | null>(null);

  const [docId, setDocId] = useState("");
  const [dirty, setDirty] = useState(false);
  const [stage, setStage] = useState("plan");
  const [status, setStatus] = useState<Status>("queued");
  const [reportMd, setReportMd] = useState("");
  const [criticIterations, setCriticIterations] = useState(0);
  const [error, setError] = useState("");
  const [approving, setApproving] = useState(false);

  useEffect(() => {
    if (!reportId) return;

    // Subscribe to SSE stream for live status updates.
    const cleanup = streamReportProgress(
      reportId,
      (s, step) => {
        setStatus(s);
        setStage(step);
      },
      async (finalStatus) => {
        setStatus(finalStatus);
        // Fetch the full report once terminal.
        try {
          const report = await getReport(reportId);
          setDocId(report.doc_id);
          setReportMd(report.report_md ?? "");
          setCriticIterations(report.critic_iterations ?? 0);
          if (report.error) setError(report.error);
        } catch (e) {
          setError((e as Error).message);
        }
      },
      setError,
    );
    cleanupRef.current = cleanup;
    return () => cleanup();
  }, [reportId]);

  async function handleApprove() {
    if (!reportId) return;
    setApproving(true);
    try {
      await approveReport(reportId);
      setStatus("approved");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setApproving(false);
    }
  }

  return (
    <Frame title="Bid analysis">
      <p className="eyebrow">TENDER REVIEW</p><h1>Bid analysis</h1>
      {reportMd&&<p className="lead">{status==="approved"?"Approved":"Ready for review"} &middot; {criticIterations} review round(s)</p>}
      {!error&&(status==="queued"||status==="running")&&<section><Tracker
        steps={["Queue analysis","Plan searches","Check eligibility, scope, dates and risks","Verify evidence","Write the report","Save findings"]}
        active={status==="queued"?0:Math.max(1,["queued","plan","specialists","critic","writer","done"].indexOf(stage))}
        label={status==="queued"?"Waiting for an available worker":"Analyzing your tender"}/>
        <p className="lead">You can return to All bids while this runs. Progress is saved automatically.</p></section>}
      {reportMd&&<section className="report">
        <nav className="tabs">{["Report","Chat & compliance","Company & search"].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</nav>
        <div hidden={tab!=="Company & search"}>{docId&&<DocumentTools docId={docId}/>}</div>
        <div hidden={tab!=="Chat & compliance"}><Review id={reportId!} locked={status==="approved"} dirty={setDirty}/></div>
        <div className="paper" hidden={tab!=="Report"}>
        <div className="tools"><button onClick={()=>download("report.md",reportMd)}>Download Markdown</button><button onClick={()=>window.print()}>Print / Save PDF</button></div>
          <ReactMarkdown skipHtml components={{ img: () => null }}>
            {reportMd}
          </ReactMarkdown>

          {status === "pending_review" && (
            <div className="tools">
              <button
                className="primary"
                onClick={handleApprove}
                disabled={approving || dirty}
              >
                {approving ? "Approving…" : "Approve Report"}
              </button>
            </div>
          )}
        </div></section>
      }

      {status === "failed" && (
        <button
          onClick={async () => {
            try {
              await request(`/api/v1/reports/${reportId}/retry`, {
                method: "POST",
              });
              window.location.reload();
            } catch (err) {
              setError((err as Error).message);
            }
          }}
        >
          Retry from saved progress
        </button>
      )}
      {/* Error display */}
      {(error || status === "failed") && (
        <div className="notice" role="alert">
          <strong>Error:</strong>{" "}
          {error || "Report generation failed. Check server logs."}
        </div>
      )}
    </Frame>
  );
}
