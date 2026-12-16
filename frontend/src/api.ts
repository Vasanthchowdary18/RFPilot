/**
 * API client — thin wrappers around fetch that handle auth headers and
 * JSON parsing.  The base URL comes from VITE_API_URL (production) or is
 * empty (local dev, proxied by Vite to http://localhost:8000).
 */

const BASE = import.meta.env.VITE_API_URL ?? "";

function authHeaders(): Record<string, string> {
  const token = localStorage.getItem("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...(options.headers ?? {}),
    },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      body?.error?.message ?? body?.detail ?? `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return body as T;
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export async function signup(
  email: string,
  password: string,
  fullName: string,
  companyName: string
): Promise<{ access_token: string; refresh_token: string }> {
  return request("/api/v1/auth/signup", {
    method: "POST",
    body: JSON.stringify({
      email,
      password,
      full_name: fullName,
      company_name: companyName,
    }),
  });
}

export async function login(
  email: string,
  password: string
): Promise<{ access_token: string; refresh_token: string }> {
  return request("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

// ── Documents ─────────────────────────────────────────────────────────────────

export async function uploadDocument(
  file: File
): Promise<{ doc_id: string; job_id: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${BASE}/api/v1/documents`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body?.error?.message ?? `HTTP ${res.status}`);
  return body;
}

export async function pollJob(jobId: string): Promise<{
  status: string;
  chunk_count?: number;
  error?: string;
}> {
  return request(`/api/v1/jobs/${jobId}`);
}

// ── Reports ───────────────────────────────────────────────────────────────────

export async function createReport(
  docId: string
): Promise<{ report_id: string; status: string }> {
  return request("/api/v1/reports", {
    method: "POST",
    body: JSON.stringify({ doc_id: docId }),
  });
}

export async function getReport(reportId: string): Promise<{
  report_id: string;
  doc_id: string;
  status: string;
  report_md: string;
  citations: string[];
  critic_iterations: number;
  error?: string;
}> {
  return request(`/api/v1/reports/${reportId}`);
}

export async function approveReport(reportId: string): Promise<{
  report_id: string;
  status: string;
  report_md: string;
}> {
  return request(`/api/v1/reports/${reportId}/approve`, { method: "POST" });
}

/**
 * Subscribe to report progress SSE stream.
 * Calls onStatus(status) for each status event.
 * Calls onDone(status) once a terminal state is reached.
 * Returns a cleanup function to close the stream.
 */
export function streamReportProgress(
  reportId: string,
  onStatus: (status: string) => void,
  onDone: (status: string) => void
): () => void {
  const token = localStorage.getItem("access_token") ?? "";
  // EventSource doesn't support custom headers, so we pass the token as a
  // query param.  The backend reads it from Authorization OR from ?token=.
  const url = `${BASE}/api/v1/reports/${reportId}/stream?token=${encodeURIComponent(token)}`;
  const es = new EventSource(url);

  es.addEventListener("status", (e: MessageEvent) => {
    const data = JSON.parse(e.data) as { status: string };
    onStatus(data.status);
  });

  es.addEventListener("done", (e: MessageEvent) => {
    const data = JSON.parse(e.data) as { status: string };
    es.close();
    onDone(data.status);
  });

  es.addEventListener("error", () => {
    es.close();
  });

  return () => es.close();
}
