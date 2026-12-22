/**
 * API client — thin wrappers around fetch that handle auth headers and
 * JSON parsing.  The base URL comes from VITE_API_URL (production) or is
 * empty (local dev, proxied by Vite to http://localhost:8000).
 */

import { inDemo } from "./demoSession";
export const BASE = import.meta.env.VITE_API_URL ?? "";

export function authHeaders(): Record<string, string> {
  const token = localStorage.getItem("access_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

let renewing: Promise<void> | undefined;

async function renew(expired: string | null) {
  if (localStorage.getItem("access_token") !== expired) return;
  const refresh = localStorage.getItem("refresh_token");
  const response = refresh ? await fetch(BASE + "/api/v1/auth/refresh", {
    method: "POST", headers: {"Content-Type":"application/json"},
    body: JSON.stringify({refresh_token: refresh}),
  }) : null;
  if (localStorage.getItem("refresh_token") !== refresh) return;
  if (!response || response.status === 401) {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    location.replace("/auth?expired=1");
    throw Error("Session expired. Sign in again.");
  }
  if (!response.ok) throw Error("Cannot renew session. Please retry.");
  const tokens = await response.json();
  if (localStorage.getItem("refresh_token") !== refresh) return;
  localStorage.setItem("access_token", tokens.access_token);
  localStorage.setItem("refresh_token", tokens.refresh_token);
}

export async function apiFetch(path: string, options: RequestInit = {}) {
  if (import.meta.env.MODE === "portfolio" || (inDemo() && !path.startsWith("/api/v1/auth/"))) {
    const { demoRequest } = await import("./demoApi");
    return demoRequest(path, options);
  }
  const token = localStorage.getItem("access_token");
  const send = () => {
    const headers = new Headers(options.headers);
    const access = localStorage.getItem("access_token");
    if (access) headers.set("Authorization", "Bearer " + access);
    else headers.delete("Authorization");
    return fetch(BASE + path, {...options, headers});
  };
  const response = await send();
  if (response.status !== 401 || path.startsWith("/api/v1/auth/")) return response;
  if (!renewing) {
    const task = navigator.locks
      ? navigator.locks.request("rfpilot-refresh", () => renew(token))
      : renew(token);
    renewing = Promise.resolve(task).then(() => undefined).finally(() => { renewing = undefined; });
  }
  await renewing;
  const retriedToken = localStorage.getItem("access_token");
  const retry = await send();
  if (retry.status === 401 && localStorage.getItem("access_token") === retriedToken) {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    location.replace("/auth?expired=1");
    throw Error("Session ended. Sign in again.");
  }
  return retry;
}

export async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await apiFetch(path, {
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
      body?.error?.message ?? (Array.isArray(body?.detail)
        ? body.detail.map((d:{msg:string})=>d.msg).join(" ")
        : body?.detail ?? (res.status >= 500 ? "Server unavailable. Try again shortly." : `HTTP ${res.status}`));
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
  const res = await apiFetch(`/api/v1/documents`, {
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
  eligibility_section:string; technical_section:string; dates_section:string; risk_section:string;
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
  onStatus: (status: string, stage: string) => void,
  onDone: (status: string) => void,
  onError: (message: string) => void
): () => void {
  const controller = new AbortController();
  async function listen() {
    const res = await apiFetch(`/api/v1/reports/${reportId}/stream`, {
      headers: authHeaders(), signal: controller.signal,
    });
    if (!res.ok || !res.body) throw new Error("Cannot load report progress. Sign in again or refresh.");
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) throw new Error("Progress stream closed. Refresh to reconnect.");
        buffer += value;
        const events = buffer.split("\n\n");
        buffer = events.pop() ?? "";
        for (const event of events) {
          const data = event.split("\n").find(line => line.startsWith("data:"));
          if (!data) continue;
          const { status, stage } = JSON.parse(data.slice(5));
          if (!status) throw new Error("Report unavailable");
          if (event.startsWith("event: done")) {
            onDone(status);
            return;
          }
          onStatus(status, stage);
        }
      }
    } finally { await reader.cancel(); }
  }
  listen().catch(err => { if (!controller.signal.aborted) onError(err.message); });
  return () => controller.abort();
}
