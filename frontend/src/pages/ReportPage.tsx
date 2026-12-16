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
import { useNavigate, useParams } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import { approveReport, getReport, streamReportProgress } from "../api";

type Status = "queued" | "running" | "pending_review" | "approved" | "failed" | string;

const STATUS_LABEL: Record<string, string> = {
  queued: "⏳ Queued",
  running: "🤖 Agents working…",
  pending_review: "✅ Ready for review",
  approved: "🎉 Approved",
  failed: "❌ Failed",
};

const STATUS_COLOR: Record<string, string> = {
  queued: "#f1f5f9",
  running: "#eff6ff",
  pending_review: "#f0fdf4",
  approved: "#ecfdf5",
  failed: "#fef2f2",
};

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", padding: "40px 20px", maxWidth: 860, margin: "0 auto" },
  nav: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 32 },
  h1: { fontSize: 22, fontWeight: 700, margin: 0 },
  back: { background: "none", border: "1px solid #e2e8f0", borderRadius: 6, padding: "6px 14px", cursor: "pointer" },
  badge: (status: string): React.CSSProperties => ({
    display: "inline-block", padding: "6px 14px", borderRadius: 20, fontSize: 14,
    fontWeight: 600, background: STATUS_COLOR[status] ?? "#f8fafc", marginBottom: 24,
  }),
  spinner: {
    width: 40, height: 40, border: "4px solid #e2e8f0", borderTopColor: "#6366f1",
    borderRadius: "50%", animation: "spin 1s linear infinite", margin: "40px auto",
  },
  mdWrap: {
    background: "#fff", borderRadius: 12, padding: 40,
    boxShadow: "0 2px 12px #0001", lineHeight: 1.7,
  },
  approveBtnWrap: { display: "flex", justifyContent: "flex-end", marginTop: 32 },
  approveBtn: {
    padding: "12px 32px", background: "#16a34a", color: "#fff", border: "none",
    borderRadius: 8, fontSize: 16, fontWeight: 600, cursor: "pointer",
  },
  err: { background: "#fef2f2", border: "1px solid #fecaca", borderRadius: 8, padding: 16, color: "#b91c1c" },
};

// Keyframes injected once into the document head.
if (!document.getElementById("rfp-spin")) {
  const style = document.createElement("style");
  style.id = "rfp-spin";
  style.textContent = "@keyframes spin { to { transform: rotate(360deg); } }";
  document.head.appendChild(style);
}

export default function ReportPage() {
  const { reportId } = useParams<{ reportId: string }>();
  const nav = useNavigate();
  const cleanupRef = useRef<(() => void) | null>(null);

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
      (s) => setStatus(s),
      async (finalStatus) => {
        setStatus(finalStatus);
        // Fetch the full report once terminal.
        try {
          const report = await getReport(reportId);
          setReportMd(report.report_md ?? "");
          setCriticIterations(report.critic_iterations ?? 0);
          if (report.error) setError(report.error);
        } catch (e) {
          setError((e as Error).message);
        }
      }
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
    <div style={s.page}>
      <nav style={s.nav}>
        <h1 style={s.h1}>Bid Analysis Report</h1>
        <button style={s.back} onClick={() => nav("/upload")}>← New Upload</button>
      </nav>

      <div style={s.badge(status)}>{STATUS_LABEL[status] ?? status}</div>
      {criticIterations > 0 && (
        <p style={{ color: "#64748b", fontSize: 13, marginTop: -16, marginBottom: 16 }}>
          Critic ran {criticIterations} iteration{criticIterations > 1 ? "s" : ""}
        </p>
      )}

      {/* Loading spinner while agents are running */}
      {(status === "queued" || status === "running") && (
        <div>
          <div style={s.spinner} />
          <p style={{ textAlign: "center", color: "#64748b" }}>
            The agent team is analysing your RFP — this takes ~60–120 s.
          </p>
        </div>
      )}

      {/* Markdown report once available */}
      {reportMd && (
        <div style={s.mdWrap}>
          <ReactMarkdown>{reportMd}</ReactMarkdown>

          {status === "pending_review" && (
            <div style={s.approveBtnWrap}>
              <button style={s.approveBtn} onClick={handleApprove} disabled={approving}>
                {approving ? "Approving…" : "Approve Report"}
              </button>
            </div>
          )}
        </div>
      )}

      {/* Error display */}
      {(error || status === "failed") && (
        <div style={{ ...s.err, marginTop: 20 }}>
          <strong>Error:</strong> {error || "Report generation failed. Check server logs."}
        </div>
      )}
    </div>
  );
}
