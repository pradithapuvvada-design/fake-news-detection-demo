import { useEffect, useState } from "react";
import { downloadReport, getFeedback, sendFeedback } from "../api/client.js";

export const VERDICT_TEXT = {
  REAL: "Likely credible",
  FAKE: "Likely misleading",
  UNCERTAIN: "Not enough signal",
};

const pct = (v) => (v == null ? "not available" : `${Math.round(v * 100)}%`);

/** The uncertain band (40 to 60) is drawn on the track so the score is read against the verdict limits. */
function Meter({ score, verdict }) {
  return (
    <div className="meter-wrap">
      <div className="meter" role="img" aria-label={`Credibility score ${score.toFixed(0)} out of 100`}>
        <div className="meter-band" />
        <div className={`meter-pin v-${verdict}`} style={{ left: `${score}%` }} />
      </div>
      <div className="meter-scale" aria-hidden="true">
        <span>Misleading</span>
        <span>Unsure</span>
        <span>Credible</span>
      </div>
    </div>
  );
}

function Highlighted({ tokens, pending }) {
  if (!tokens?.length) {
    return <p className="muted">{pending ? "Finding the words that matter…" : "Word-level explanation is not available for this result."}</p>;
  }
  return (
    <p className="tokens" aria-label="Text with word importance highlights">
      {tokens.map((t, i) => {
        const cls = t.weight < -0.15 ? "tok-fake" : t.weight > 0.15 ? "tok-real" : "";
        return (
          <span key={i} className={cls} style={cls ? { "--s": Math.min(1, Math.abs(t.weight)).toFixed(2) } : undefined}>
            {t.token}{" "}
          </span>
        );
      })}
    </p>
  );
}

function Feedback({ analysisId }) {
  const [vote, setVote] = useState(null);
  const [comment, setComment] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getFeedback(analysisId)
      .then((f) => {
        if (f) {
          setVote(f.vote);
          setComment(f.comment || "");
        }
      })
      .catch(() => {});
  }, [analysisId]);

  async function send(v) {
    setError("");
    try {
      await sendFeedback(analysisId, v, comment);
      setVote(v);
      setSaved(true);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="feedback">
      <h2>Was this result right?</h2>
      <div className="row">
        <button className={vote === "correct" ? "chip on" : "chip"} onClick={() => send("correct")} aria-pressed={vote === "correct"}>
          Yes, it looks right
        </button>
        <button className={vote === "incorrect" ? "chip on" : "chip"} onClick={() => send("incorrect")} aria-pressed={vote === "incorrect"}>
          No, it looks wrong
        </button>
      </div>
      <label htmlFor="fb-comment" className="hint">Add a note for the fact-checkers (optional)</label>
      <textarea id="fb-comment" rows={2} maxLength={1000} value={comment} onChange={(e) => { setComment(e.target.value); setSaved(false); }} />
      {vote && !saved && <button className="link" onClick={() => send(vote)}>Save note</button>}
      {saved && <p className="muted" role="status">Thanks. Your feedback was saved.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

export default function Result({ result, analysisId, user, pending = false }) {
  const [error, setError] = useState("");
  const { verdict, score, components, indicators, domain, shap_tokens, model_version, scraped } = result;

  async function pdf() {
    setError("");
    try {
      await downloadReport(analysisId);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <section className="result" aria-live="polite">
      <div className="verdict-row">
        <div>
          <p className={`verdict v-${verdict}`}>{VERDICT_TEXT[verdict]}</p>
          <p className="muted">Credibility score {score.toFixed(1)} out of 100{result.cached ? " (saved result)" : ""}</p>
        </div>
        <Meter score={score} verdict={verdict} />
      </div>

      {result.verified_by_fact_checker && (
        <p className="badge">
          Verified by a fact-checker. The model first said: {VERDICT_TEXT[result.original_verdict] || result.original_verdict}.
        </p>
      )}

      {scraped?.title && (
        <p className="source">
          <strong>{scraped.title}</strong>
          {scraped.author ? ` by ${scraped.author}` : ""}
          {scraped.publish_date ? `, ${scraped.publish_date.slice(0, 10)}` : ""}
        </p>
      )}

      <dl className="facts">
        <div><dt>Language model</dt><dd>{pct(components.roberta)}</dd></div>
        <div><dt>Writing style</dt><dd>{pct(components.stylometric)}</dd></div>
        <div><dt>Website trust</dt><dd>{pct(components.domain)}</dd></div>
        <div><dt>Sensationalism</dt><dd>{pct(indicators.sensationalism)}</dd></div>
        <div><dt>Clickbait headline</dt><dd>{indicators.clickbait == null ? "n/a" : indicators.clickbait ? "Yes" : "No"}</dd></div>
        <div><dt>Tone</dt><dd>{indicators.sentiment}{indicators.sentiment !== "neutral" ? ` (${pct(indicators.sentiment_intensity)})` : ""}</dd></div>
      </dl>

      {domain.domain && (
        <p className="muted">
          Source: {domain.domain}.{" "}
          {domain.available ? `Domain age ${domain.age_days} days.` : "Domain age could not be checked."}{" "}
          {domain.list_type === "trusted" && "On the trusted list."}
          {domain.list_type === "flagged" && "On the flagged list."}
        </p>
      )}

      <h2>Why this result</h2>
      <p className="legend">
        <span className="tok-fake" style={{ "--s": 0.8 }}>Pushes toward misleading</span>{" "}
        <span className="tok-real" style={{ "--s": 0.8 }}>Pushes toward credible</span>
      </p>
      <Highlighted tokens={shap_tokens} pending={pending} />

      {user && !pending && analysisId && (
        <div className="actions">
          <button className="secondary" onClick={pdf}>Download PDF report</button>
        </div>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {user && !pending && analysisId && <Feedback analysisId={analysisId} />}

      <p className="muted small">
        This is an automated estimate, not a fact-check. Model version {model_version}.
      </p>
    </section>
  );
}
