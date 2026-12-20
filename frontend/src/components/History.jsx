import { useCallback, useEffect, useState } from "react";
import { deleteAllHistory, deleteHistoryItem, getJob, listHistory } from "../api/client.js";
import Result, { VERDICT_TEXT } from "./Result.jsx";

export default function History({ user }) {
  const [filters, setFilters] = useState({ verdict: "", q: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await listHistory({ ...filters, page, page_size: 10 }));
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, [filters, page]);
  useEffect(() => { load(); }, [load]);

  async function view(id) {
    try {
      const job = await getJob(id);
      setOpen({ id, job });
    } catch (e) {
      setError(e.message);
    }
  }
  async function remove(id) {
    await deleteHistoryItem(id);
    if (open?.id === id) setOpen(null);
    load();
  }
  async function removeAll() {
    if (!window.confirm("Delete your whole history? This cannot be undone.")) return;
    await deleteAllHistory();
    setOpen(null);
    setPage(1);
    load();
  }

  if (open) {
    return (
      <>
        <button className="link" onClick={() => setOpen(null)}>Back to history</button>
        {open.job.result ? <Result result={open.job.result} analysisId={open.id} user={user} /> : <p className="error">{open.job.error || "No result stored."}</p>}
      </>
    );
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  return (
    <>
      <h1>Your history</h1>
      <div className="row filters">
        <div>
          <label htmlFor="h-q" className="hint">Search</label>
          <input id="h-q" type="text" value={filters.q} onChange={(e) => { setPage(1); setFilters({ ...filters, q: e.target.value }); }} />
        </div>
        <div>
          <label htmlFor="h-v" className="hint">Result</label>
          <select id="h-v" value={filters.verdict} onChange={(e) => { setPage(1); setFilters({ ...filters, verdict: e.target.value }); }}>
            <option value="">All</option>
            {Object.entries(VERDICT_TEXT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {data && data.items.length === 0 && <p className="muted">Nothing here yet. Run a check and it will show up in this list.</p>}
      <ul className="list">
        {data?.items.map((i) => (
          <li key={i.id}>
            <button className="list-main" onClick={() => view(i.id)}>
              <span className={`pill v-${i.verdict || "NONE"}`}>{i.verdict ? VERDICT_TEXT[i.verdict] : i.status === "failed" ? "Failed" : "Pending"}</span>
              <span className="list-title">{i.title}</span>
              <span className="muted small">{new Date(i.created_at).toLocaleString()}{i.score != null ? `, score ${i.score.toFixed(0)}` : ""}</span>
            </button>
            <button className="link danger" onClick={() => remove(i.id)} aria-label={`Delete ${i.title}`}>Delete</button>
          </li>
        ))}
      </ul>
      {data && data.total > 0 && (
        <div className="row between">
          <span className="muted">{data.total} checks, page {page} of {pages}</span>
          <span>
            <button className="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>{" "}
            <button className="secondary" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </span>
        </div>
      )}
      {data?.total > 0 && <button className="link danger" onClick={removeAll}>Delete all history</button>}
    </>
  );
}
