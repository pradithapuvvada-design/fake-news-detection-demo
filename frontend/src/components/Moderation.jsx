import { useCallback, useEffect, useState } from "react";
import { modDetail, modExport, modOverride, modQueue } from "../api/client.js";
import { VERDICT_TEXT } from "./Result.jsx";

const REASON = { low_confidence: "Model unsure", feedback: "Users disagree" };

function Detail({ id, onDone }) {
  const [d, setD] = useState(null);
  const [verdict, setVerdict] = useState("FAKE");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  useEffect(() => { modDetail(id).then(setD).catch((e) => setError(e.message)); }, [id]);

  async function save(e) {
    e.preventDefault();
    setError("");
    try {
      await modOverride(id, verdict, reason);
      onDone();
    } catch (err) {
      setError(err.message);
    }
  }
  if (!d) return <p className="muted">{error || "Loading…"}</p>;
  const r = d.result;
  return (
    <>
      <button className="link" onClick={onDone}>Back to the queue</button>
      <h1>Review a result</h1>
      <p className="muted">Model says <strong>{VERDICT_TEXT[r.verdict]}</strong>, score {r.score.toFixed(1)}. Model {r.model_version}.</p>
      <h2>Text that was analyzed</h2>
      <p className="excerpt">{(d.analyzed_text || d.content).slice(0, 2000)}</p>
      <h2>User feedback</h2>
      {d.feedback.length === 0 ? <p className="muted">No feedback yet.</p> : (
        <ul className="plain">{d.feedback.map((f, i) => <li key={i}><strong>{f.vote === "incorrect" ? "Wrong" : "Right"}</strong>{f.comment ? `: ${f.comment}` : ""}</li>)}</ul>
      )}
      {d.actions.length > 0 && (
        <>
          <h2>Earlier reviews</h2>
          <ul className="plain">{d.actions.map((a, i) => <li key={i}>{a.moderator || "A reviewer"} changed {a.old_verdict} to {a.new_verdict}: {a.reason}</li>)}</ul>
        </>
      )}
      <form onSubmit={save} className="card">
        <h2>Set the final verdict</h2>
        <label htmlFor="ov" className="hint">Verdict</label>
        <select id="ov" value={verdict} onChange={(e) => setVerdict(e.target.value)}>
          {Object.entries(VERDICT_TEXT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <label htmlFor="why" className="hint">Reason (required, at least 5 characters)</label>
        <textarea id="why" rows={3} required minLength={5} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} />
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary">Save verdict</button>
      </form>
    </>
  );
}

export default function Moderation() {
  const [filters, setFilters] = useState({ reason: "", sort: "date" });
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => modQueue(filters).then((x) => { setItems(x); setError(""); }).catch((e) => setError(e.message)), [filters]);
  useEffect(() => { load(); }, [load]);

  if (open) return <Detail id={open} onDone={() => { setOpen(null); load(); }} />;
  return (
    <>
      <h1>Review queue</h1>
      <p className="muted">Results the model was unsure about, or that users marked as wrong.</p>
      <div className="row filters">
        <div>
          <label htmlFor="m-r" className="hint">Show</label>
          <select id="m-r" value={filters.reason} onChange={(e) => setFilters({ ...filters, reason: e.target.value })}>
            <option value="">Everything</option>
            <option value="low_confidence">Model unsure</option>
            <option value="feedback">Users disagree</option>
          </select>
        </div>
        <div>
          <label htmlFor="m-s" className="hint">Sort by</label>
          <select id="m-s" value={filters.sort} onChange={(e) => setFilters({ ...filters, sort: e.target.value })}>
            <option value="date">Newest</option>
            <option value="confidence">Least decisive</option>
            <option value="feedback">Most feedback</option>
          </select>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {items && items.length === 0 && <p className="muted">The queue is empty. New items appear when the model is unsure or users report a wrong result.</p>}
      <ul className="list">
        {items?.map((i) => (
          <li key={i.id}>
            <button className="list-main" onClick={() => setOpen(i.id)}>
              <span className={`pill v-${i.verdict}`}>{VERDICT_TEXT[i.verdict]}</span>
              <span className="list-title">{i.title}</span>
              <span className="muted small">
                Score {i.score.toFixed(0)}, {i.reasons.map((r) => REASON[r]).join(" and ")}
                {i.incorrect_votes + i.correct_votes > 0 ? `, ${i.incorrect_votes} wrong / ${i.correct_votes} right votes` : ""}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <h2>Export for retraining</h2>
      <p className="muted">Reviewed items only: text, the model's verdict and the final label. No user details.</p>
      <div className="row">
        <button className="secondary" onClick={() => modExport("csv")}>Download CSV</button>
        <button className="secondary" onClick={() => modExport("json")}>Download JSON</button>
      </div>
    </>
  );
}
