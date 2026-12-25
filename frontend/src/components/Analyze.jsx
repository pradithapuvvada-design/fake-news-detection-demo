import { useEffect, useRef, useState } from "react";
import { analyze, watchJob } from "../api/client.js";
import Result from "./Result.jsx";

const TABS = [
  { id: "text", label: "Article text", hint: "Paste the article body (at least 50 characters)." },
  { id: "headline", label: "Headline", hint: "Paste a single headline (10 to 300 characters)." },
  { id: "url", label: "Link", hint: "Paste a full link starting with http:// or https://." },
];

const PROGRESS = {
  queued: "Waiting for a free worker…",
  scraping: "Reading the page…",
  analyzing: "Checking the text…",
  explaining: "Finding the words that matter…",
};

export default function Analyze({ user, onRequireLogin }) {
  const [tab, setTab] = useState("text");
  const [content, setContent] = useState("");
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const stop = useRef(() => {});

  useEffect(() => () => stop.current(), []);
  const current = TABS.find((t) => t.id === tab);

  async function onSubmit() {
    stop.current();
    setBusy(true);
    setError("");
    setJob(null);
    try {
      const created = await analyze(tab, content);
      setJob(created);
      stop.current = watchJob(created.job_id, (j) => {
        setJob({ ...j, job_id: created.job_id });
        if (j.status === "done" || j.status === "failed") {
          setBusy(false);
          if (j.status === "failed") setError(j.error || "The analysis failed. Try again.");
        }
      });
    } catch (e) {
      setBusy(false);
      setError(e.message);
    }
  }

  const failedLink = job?.status === "failed" && tab === "url";
  const shown = job?.result;

  return (
    <>
      <header className="analyze-intro">
        <h1>Check a news story</h1>
        <p className="muted">Paste a story, a headline or a link to see how credible it looks and why.</p>
        {!user && (
          <p className="muted small-top">
            Guests can run 5 checks per hour. <button className="link" onClick={onRequireLogin}>Log in</button> to keep a history and download reports.
          </p>
        )}
      </header>

      <section className="analyzer-panel" aria-label="News analysis form">
      <div role="tablist" aria-label="Input type" className="tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            className={tab === t.id ? "tab active" : "tab"}
            onClick={() => { setTab(t.id); setError(""); }}
          >
            {t.label}
          </button>
        ))}
      </div>

      <label htmlFor="input" className="hint">{current.hint}</label>
      {tab === "text" ? (
        <textarea id="input" rows={8} value={content} onChange={(e) => setContent(e.target.value)} />
      ) : (
        <input id="input" type="text" value={content} onChange={(e) => setContent(e.target.value)} />
      )}

      {error && <p className="error" role="alert">{error}</p>}
      {failedLink && (
        <button className="link" onClick={() => { setTab("text"); setContent(""); setError(""); setJob(null); }}>
          Switch to pasting the article text
        </button>
      )}

      <button className="primary" onClick={onSubmit} disabled={busy || !content.trim()}>
        {busy ? "Analyzing…" : "Analyze"}
      </button>
      {busy && job && PROGRESS[job.status] && <p className="muted" role="status">{PROGRESS[job.status]}</p>}

      </section>
      {shown && (
        <Result
          result={shown}
          analysisId={job.job_id}
          user={user}
          pending={job.status !== "done"}
        />
      )}
    </>
  );
}
