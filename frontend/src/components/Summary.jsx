import { useState } from "react";
import { api } from "../api.js";

const SOURCE = { llm: "written by AI", llm_regenerated: "written by AI (second try)", template: "standard wording",
                 refusal: "fixed answer" };

// Shows which guardrails ran on a text, so nobody has to take the AI's word for it.
export function Checks({ result }) {
  const n = result.checks.number, l = result.checks.language;
  return (
    <div className="checks">
      <span className={`pill ${n.passed ? "ok" : "warn"}`} title={n.unmatched.join(", ")}>
        <span className="dot" /> numbers {n.passed ? "match the data" : "failed"}</span>
      <span className={`pill ${l.passed ? "ok" : "warn"}`} title={l.terms.join(", ")}>
        <span className="dot" /> no diagnostic language</span>
      <span className="pill">{SOURCE[result.source] || result.source}</span>
    </div>
  );
}

export function SummaryCard({ id, version, initial, readOnly }) {
  const [result, setResult] = useState(initial || null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function generate() {
    setBusy(true);
    setError("");
    try { setResult(await api.summary(id, version)); } catch (e) { setError(e.message); }
    setBusy(false);
  }

  return (
    <div className="card">
      <div className="row spread" style={{ marginBottom: result ? 12 : 0 }}>
        <h2 style={{ margin: 0 }}>summary</h2>
        {!readOnly && <button onClick={generate} disabled={busy}>{busy ? "Writing…" : result ? "Rewrite" : "Write summary"}</button>}
      </div>
      {!result && readOnly && <p className="dim" style={{ margin: 0 }}>No summary was written for this report.</p>}
      {error && <p className="problems">{error}</p>}
      {result && (
        <div className="enter">
          <p className="prose">{result.owner_summary}</p>
          <Checks result={result} />
          <details style={{ marginTop: 12 }}>
            <summary className="dim" style={{ cursor: "pointer" }}>note for your vet</summary>
            <p style={{ marginBottom: 0 }}>{result.vet_note}</p>
          </details>
        </div>
      )}
    </div>
  );
}

export function AskBox({ id, version }) {
  const [q, setQ] = useState("");
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);

  async function ask(e) {
    e.preventDefault();
    if (!q.trim()) return;
    setBusy(true);
    try {
      const r = await api.ask(id, q, version);
      setHistory((h) => [{ q, ...r }, ...h]);
      setQ("");
    } catch (err) {
      setHistory((h) => [{ q, answer: err.message, error: true }, ...h]);
    }
    setBusy(false);
  }

  return (
    <div className="card">
      <h2>ask about this report</h2>
      <form className="row" onSubmit={ask}>
        <input style={{ flex: 1 }} value={q} onChange={(e) => setQ(e.target.value)}
               placeholder="e.g. What does duty factor mean?" aria-label="Your question" />
        <button className="primary" disabled={busy || !q.trim()}>{busy ? "…" : "Ask"}</button>
      </form>
      {history.map((h, i) => (
        <div key={history.length - i} className="answer soft enter">
          <small className="dim">{h.q}</small>
          <p style={{ margin: "4px 0 0", color: "var(--ink)" }}>{linkify(h.answer)}</p>
          {h.checks && <Checks result={h} />}
        </div>
      ))}
    </div>
  );
}

function linkify(text) {
  return text.split(/(https?:\/\/\S+)/).map((part, i) =>
    /^https?:\/\//.test(part) ? <a key={i} href={part} target="_blank" rel="noreferrer">{part}</a> : part);
}
