import { useEffect, useState } from "react";
import { api, waitForJob } from "../api.js";
import { navigate } from "../App.jsx";

const STATES = ["queued", "running", "done"];

export default function Home() {
  const [video, setVideo] = useState(null);
  const [csv, setCsv] = useState(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [problems, setProblems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState(null);
  const [past, setPast] = useState([]);

  useEffect(() => { api.list().then(setPast).catch(() => {}); }, []);

  async function submit(e) {
    e.preventDefault();
    setProblems([]);
    setJob(null);
    setBusy(true);
    const form = new FormData();
    form.append("video", video);
    if (csv) form.append("landmarks", csv);
    if (from !== "") form.append("from_s", from);
    if (to !== "") form.append("to_s", to);
    try {
      const created = await api.upload(form);
      setJob({ id: created.job_id, state: "queued" });
      const done = await waitForJob(created.job_id, setJob);
      if (done.state === "done") navigate(`/a/${created.analysis_id}`);
    } catch (err) {
      setProblems(err.problems);
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    const j = await api.retry(job.id);
    setJob(j);
    setBusy(true);
    const done = await waitForJob(j.id, setJob);
    setBusy(false);
    if (done.state === "done") navigate(`/a/${done.analysis_id}`);
  }

  return (
    <>
      <section className="enter">
        <p style={{ marginTop: 0 }}>
          Upload a short <b>side-on</b> video of your dog walking. We find each step, time it the way a published
          gait study does, and tell you plainly when the video isn't clear enough to measure.
        </p>
      </section>

      <section className="enter">
        <h2>new analysis</h2>
        <form className="card" onSubmit={submit}>
          <div className="grid2">
            <label>Video (MP4 or MOV, side view)
              <input type="file" accept="video/*" onChange={(e) => setVideo(e.target.files[0] || null)} required />
            </label>
            <label>Landmarks CSV from the Colab notebook <span className="dim">(optional for known clips)</span>
              <input type="file" accept=".csv,text/csv" onChange={(e) => setCsv(e.target.files[0] || null)} />
            </label>
            <label>Start time, seconds <span className="dim">(optional)</span>
              <input type="number" step="0.1" min="0" value={from} onChange={(e) => setFrom(e.target.value)} placeholder="e.g. 60.0" />
            </label>
            <label>End time, seconds <span className="dim">(optional)</span>
              <input type="number" step="0.1" min="0" value={to} onChange={(e) => setTo(e.target.value)} placeholder="e.g. 63.7" />
            </label>
          </div>
          <div className="row spread" style={{ marginTop: 14 }}>
            <small className="dim">We check length, frame rate and resolution before anything runs.</small>
            <button className="primary" disabled={!video || busy}>{busy ? "Working…" : "Analyse"}</button>
          </div>
          {problems.length > 0 && (
            <div className="soft enter" style={{ marginTop: 14 }} role="alert">
              <b>This video can't be analysed yet</b>
              <ul className="problems">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
            </div>
          )}
          {job && <JobStatus job={job} onRetry={retry} />}
        </form>
      </section>

      {past.length > 0 && (
        <section className="enter">
          <h2>past analyses</h2>
          {past.map((a) => (
            <a key={a.id} className="item" href={`/a/${a.id}`} onClick={(e) => { e.preventDefault(); navigate(`/a/${a.id}`); }}>
              <div className="t">
                <b>{a.clip_id}</b>
                <small className="mono">{a.id} · v{a.latest_version} · {new Date(a.created_at * 1000).toLocaleString()}</small>
              </div>
              <span className={`pill ${a.latest_state === "done" ? "ok" : a.latest_state === "failed" ? "warn" : ""}`}>{a.latest_state}</span>
            </a>
          ))}
        </section>
      )}
    </>
  );
}

function JobStatus({ job, onRetry }) {
  const failed = job.state === "failed";
  const step = STATES.indexOf(job.state);
  return (
    <div className="soft enter" style={{ marginTop: 14 }} aria-live="polite">
      <div className="row">
        {STATES.map((s, i) => (
          <span key={s} className={`pill ${i < step || job.state === "done" ? "ok" : ""}`}>
            <span className={`dot ${i === step && job.state !== "done" ? "pulse" : ""}`} /> {s}
          </span>
        ))}
        {failed && <span className="pill warn"><span className="dot" /> failed</span>}
        <small className="dim mono">{job.id}</small>
      </div>
      {failed && (
        <div style={{ marginTop: 10 }}>
          <small>{job.error}</small>
          <div style={{ marginTop: 8 }}><button onClick={onRetry}>Retry</button></div>
        </div>
      )}
    </div>
  );
}
