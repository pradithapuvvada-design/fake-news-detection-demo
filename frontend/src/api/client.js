// All backend calls go through here. Shapes match backend/app/schemas/analysis.py and schemas/api.py.
// Local dev: "/api" is proxied to the backend by Vite (see vite.config.js).
// Hosted frontend: build with VITE_API_BASE=https://your-backend.example.com  (and add the site to CORS_ORIGINS).
const BASE = (import.meta.env.VITE_API_BASE || "/api").replace(/\/$/, "");
const KEY = "fnd_tokens";

let tokens = null;
try {
  tokens = JSON.parse(localStorage.getItem(KEY) || "null");
} catch {
  tokens = null;
}

export const isLoggedIn = () => Boolean(tokens?.access_token);

function saveTokens(t) {
  tokens = t;
  try {
    if (t) localStorage.setItem(KEY, JSON.stringify(t));
    else localStorage.removeItem(KEY);
  } catch {
    /* storage unavailable: the session just lasts until the page closes */
  }
}

export function logout() {
  saveTokens(null);
  window.dispatchEvent(new Event("fnd-logout"));
}

function messageFrom(body, fallback) {
  // FastAPI validation errors arrive as { detail: [{ msg: "..." }] }, others as { detail: "..." }
  if (Array.isArray(body?.detail)) return body.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(" ");
  return body?.detail || fallback;
}

async function refresh() {
  if (!tokens?.refresh_token) return false;
  const res = await fetch(`${BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: tokens.refresh_token }),
  });
  if (!res.ok) return false;
  saveTokens(await res.json());
  return true;
}

async function request(path, { method = "GET", json, form, blob = false } = {}, retried = false) {
  const headers = {};
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form) {
    body = new URLSearchParams(form);
  }
  if (tokens?.access_token) headers.Authorization = `Bearer ${tokens.access_token}`;

  let res;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body });
  } catch {
    throw new Error("Could not reach the server. Check that the backend is running and the API address is correct.");
  }
  if (res.status === 401 && tokens && !retried && !path.startsWith("/auth/login")) {
    if (await refresh()) return request(path, { method, json, form, blob }, true);
    logout();
    throw new Error("Your session expired. Log in again.");
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const hint = [404, 502, 503, 504].includes(res.status)
      ? " Check that the backend is running and the API address is correct."
      : "";
    const e = new Error(messageFrom(err, `The server returned an error (HTTP ${res.status}).${hint} Look at the backend log for details.`));
    e.status = res.status;
    throw e;
  }
  if (res.status === 204) return null;
  return blob ? res.blob() : res.json();
}

const qs = (params = {}) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null));
  return q.toString() ? `?${q}` : "";
};

export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// ---- auth
export const register = (email, password) => request("/auth/register", { method: "POST", json: { email, password } });
export async function login(email, password) {
  saveTokens(await request("/auth/login", { method: "POST", form: { username: email, password } }));
  return me();
}
export const me = () => request("/auth/me");
export const deleteAccount = async () => {
  await request("/auth/me", { method: "DELETE" });
  saveTokens(null);
};
export const forgotPassword = (email) => request("/auth/forgot-password", { method: "POST", json: { email } });
export const resetPassword = (token, new_password) =>
  request("/auth/reset-password", { method: "POST", json: { token, new_password } });

// ---- analysis
export const analyze = (input_type, content) => request("/analyze", { method: "POST", json: { input_type, content } });
export const getJob = (jobId) => request(`/analyze/${jobId}`);

/** Calls onUpdate(job) as the job progresses. Uses the WebSocket, falls back to polling. Returns a stop function. */
export function watchJob(jobId, onUpdate) {
  let stopped = false;
  let timer = null;
  let ws = null;
  const finished = (j) => j.status === "done" || j.status === "failed";

  const poll = async () => {
    if (stopped) return;
    try {
      const job = await getJob(jobId);
      onUpdate(job);
      if (finished(job)) return;
    } catch (e) {
      onUpdate({ status: "failed", error: e.message });
      return;
    }
    timer = setTimeout(poll, 1000);
  };

  try {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const origin = BASE.startsWith("http") ? BASE.replace(/^http/, "ws") : `${proto}://${location.host}${BASE}`;
    const token = tokens?.access_token ? `?token=${encodeURIComponent(tokens.access_token)}` : "";
    ws = new WebSocket(`${origin}/ws/jobs/${jobId}${token}`);
    ws.onmessage = (ev) => {
      const job = JSON.parse(ev.data);
      if (job.detail) return poll(); // "Job not found" or similar: let the REST call explain
      onUpdate(job);
    };
    ws.onerror = () => {
      ws = null;
      poll();
    };
  } catch {
    poll();
  }
  return () => {
    stopped = true;
    clearTimeout(timer);
    if (ws) ws.close();
  };
}

// ---- history, reports, feedback
export const listHistory = (params) => request(`/history${qs(params)}`);
export const deleteHistoryItem = (id) => request(`/history/${id}`, { method: "DELETE" });
export const deleteAllHistory = () => request("/history", { method: "DELETE" });
export const downloadReport = async (id) => saveBlob(await request(`/reports/${id}/pdf`, { blob: true }), `credibility-report-${id.slice(0, 8)}.pdf`);
export const sendFeedback = (analysis_id, vote, comment) =>
  request("/feedback", { method: "POST", json: { analysis_id, vote, comment: comment || null } });
export const getFeedback = (id) => request(`/feedback/${id}`);

// ---- moderation (Fact-Checker, Admin)
export const modQueue = (params) => request(`/moderation/queue${qs(params)}`);
export const modDetail = (id) => request(`/moderation/${id}`);
export const modOverride = (analysis_id, new_verdict, reason) =>
  request("/moderation/override", { method: "POST", json: { analysis_id, new_verdict, reason } });
export const modExport = async (format) => saveBlob(await request(`/moderation/export?format=${format}`, { blob: true }), `reviewed-samples.${format}`);
export const listDomains = () => request("/domains");
export const putDomain = (domain, list_type) =>
  request(`/domains/${encodeURIComponent(domain)}`, { method: "PUT", json: { list_type } });
export const deleteDomain = (domain) => request(`/domains/${encodeURIComponent(domain)}`, { method: "DELETE" });

// ---- admin
export const listUsers = () => request("/admin/users");
export const updateUser = (id, patch) => request(`/admin/users/${id}`, { method: "PATCH", json: patch });
