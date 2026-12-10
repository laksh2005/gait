import { useCallback, useEffect, useState } from "react";
import { api, videoUrl, waitForJob } from "../api.js";
import ReportView from "../components/ReportView.jsx";

const TUNABLE = ["contact_speed_bl_per_s", "lowpass_hz", "min_likelihood", "max_gap_s", "median_window_s",
                 "min_stance_s", "min_swing_s", "max_interp_fraction", "side_view_min_ratio", "min_accepted_cycles"];

export default function Report({ id }) {
  const [version, setVersion] = useState(() => Number(new URLSearchParams(location.search).get("v")) || null);
  const [analysis, setAnalysis] = useState(null);
  const [tracks, setTracks] = useState(null);
  const [versions, setVersions] = useState([]);
  const [error, setError] = useState("");

  const load = useCallback(async (v) => {
    try {
      const [a, t, vs] = await Promise.all([api.analysis(id, v), api.tracks(id, v), api.versions(id)]);
      setAnalysis(a);
      setTracks(t);
      setVersions(vs);
      history.replaceState(null, "", `/a/${id}?v=${a.version}`);
    } catch (e) {
      setError(e.message);
    }
  }, [id]);
  useEffect(() => { load(version); }, [load, version]);

  if (error) return <p className="problems">{error}</p>;
  if (!analysis || !tracks) return <p className="dim">Loading…</p>;

  const review = async (cycleId, body) => setAnalysis(await api.review(id, cycleId, { ...body, version: analysis.version }));

  return (
    <ReportView analysis={analysis} tracks={tracks} videoSrc={videoUrl(id)} onReview={review}>
      <section className="enter grid2">
        <Versions versions={versions} current={analysis.version} onPick={setVersion} id={id} params={analysis.params}
                  onNew={(v) => { setVersion(v); }} />
        <ShareLinks id={id} version={analysis.version} />
      </section>
    </ReportView>
  );
}

function Versions({ id, versions, current, onPick, params, onNew }) {
  const [name, setName] = useState(TUNABLE[0]);
  const [value, setValue] = useState("");
  const [status, setStatus] = useState(null);

  async function rerun(e) {
    e.preventDefault();
    setStatus({ state: "queued" });
    try {
      const r = await api.rerun(id, { [name]: value }, current);
      const job = await waitForJob(r.job_id, setStatus);
      if (job.state === "done") { setStatus(null); onNew(r.version); }
    } catch (err) {
      setStatus({ state: "failed", error: err.message });
    }
  }

  return (
    <div className="card">
      <h2>versions</h2>
      {versions.map((v) => (
        <div key={v.version} className="item" onClick={() => v.state === "done" && onPick(v.version)} role="button" tabIndex={0}
             onKeyDown={(e) => e.key === "Enter" && v.state === "done" && onPick(v.version)}
             style={{ background: v.version === current ? "var(--soft)" : undefined }}>
          <div className="t">
            <b>v{v.version}</b> <small>{diff(versions[0]?.params, v.params) || "default parameters"}</small>
          </div>
          <span className={`pill ${v.state === "done" ? "ok" : v.state === "failed" ? "warn" : ""}`}>{v.state}</span>
        </div>
      ))}
      <form onSubmit={rerun} style={{ marginTop: 12 }}>
        <small className="dim">Re-run with one changed parameter (creates a new version; old ones are kept)</small>
        <div className="row" style={{ marginTop: 6 }}>
          <select style={{ flex: "2 1 160px" }} value={name} onChange={(e) => setName(e.target.value)} aria-label="Parameter">
            {TUNABLE.map((t) => <option key={t}>{t}</option>)}
          </select>
          <input style={{ flex: "1 1 70px" }} type="number" step="any" value={value} placeholder={String(params[name])}
                 onChange={(e) => setValue(e.target.value)} aria-label="New value" required />
          <button disabled={status && status.state !== "failed"}>Re-run</button>
        </div>
        {status && <small className={status.state === "failed" ? "problems" : "dim"}>{status.state === "failed" ? status.error : `job ${status.state}…`}</small>}
      </form>
    </div>
  );
}

function diff(base, p) {
  if (!base || !p) return "";
  return Object.keys(p).filter((k) => p[k] !== base[k]).map((k) => `${k} ${base[k]} → ${p[k]}`).join(", ");
}

function ShareLinks({ id, version }) {
  const [links, setLinks] = useState([]);
  const refresh = useCallback(() => api.shares(id).then(setLinks), [id]);
  useEffect(() => { refresh(); }, [refresh]);

  return (
    <div className="card">
      <h2>vet share links</h2>
      <p className="dim" style={{ marginTop: 0 }}>A read-only link to this one version. It shows nothing else and can be revoked.</p>
      <button className="primary" onClick={async () => { await api.share(id, version); refresh(); }}>Create link for v{version}</button>
      <div style={{ marginTop: 10 }}>
        {links.map((l) => (
          <div key={l.token} className="item">
            <div className="t">
              {l.revoked_at ? <s className="mono dim">…/share/{l.token.slice(0, 8)}</s>
                : <a className="mono" href={l.url} target="_blank" rel="noreferrer">…/share/{l.token.slice(0, 8)}</a>}
              <small>v{l.version} · {l.revoked_at ? "revoked" : "active"}</small>
            </div>
            {!l.revoked_at && (
              <>
                <button className="ghost" onClick={() => navigator.clipboard.writeText(l.url)}>copy</button>
                <button className="ghost" onClick={async () => { await api.revoke(id, l.token); refresh(); }}>revoke</button>
              </>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
