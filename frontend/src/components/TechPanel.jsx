import { useState } from "react";
import { fmt, reason } from "../labels.js";
import LinePlot from "./LinePlot.jsx";

// Technical detail: model and params, landmark map, camera motion, raw vs cleaned tracks, rejection reasons.
export default function TechPanel({ analysis, tracks, frame, onSeek }) {
  const a = analysis;
  const n = tracks.camera.dx.length;
  const fps = a.video.fps;
  const names = Object.keys(tracks.raw).sort();
  const [lm, setLm] = useState(names.includes("front_left_paw") ? "front_left_paw" : names[0]);
  const raw = tracks.raw[lm], clean = tracks.clean[lm];

  return (
    <div style={{ display: "grid", gap: 24, paddingTop: 8 }}>
      <div>
        <h2>model</h2>
        <div className="soft mono" style={{ fontSize: 12.5 }}>
          <div>{a.source.pose_model} · {a.source.detector || "detector n/a"} · DeepLabCut {a.source.deeplabcut_version || "n/a"}</div>
          <div className="dim">{a.source.pose_model_licence}</div>
          <div className="dim">{a.source.inference}</div>
        </div>
      </div>

      <div>
        <h2>parameters (version {a.version})</h2>
        <div className="table-wrap"><table><tbody>
          {Object.entries(a.params).map(([k, v]) => (
            <tr key={k}><td className="mono dim">{k}</td><td className="num">{typeof v === "number" ? v : String(v)}</td></tr>
          ))}
        </tbody></table></div>
      </div>

      <div>
        <h2>landmark map (paper → pose model)</h2>
        <div className="table-wrap"><table>
          <thead><tr><th>paper</th><th>model</th><th>status</th><th>note</th></tr></thead>
          <tbody>{a.landmark_map.map((m) => (
            <tr key={m.paper}>
              <td>{m.paper}</td><td className="mono">{m.source || "—"}</td>
              <td><span className={`pill ${m.status === "mapped" ? "ok" : m.status === "missing" ? "warn" : ""}`}>{m.status}</span></td>
              <td className="dim">{m.note || ""}</td>
            </tr>))}
          </tbody>
        </table></div>
      </div>

      <div>
        <h2>camera motion</h2>
        <p className="dim" style={{ marginTop: 0 }}>{a.camera_motion.method}. Median pan{" "}
          <span className="mono">{fmt(a.camera_motion.median_abs_dx_px_per_frame, 1)} px/frame</span>,{" "}
          {a.camera_motion.frames_unreliable} unreliable frames, median {a.camera_motion.median_inliers} matched background points.</p>
        <LinePlot n={n} fps={fps} height={150} yLabel="background shift · px/frame (x solid, y dashed)" yMin={Math.min(0, ...tracks.camera.dx, ...tracks.camera.dy)}
                  series={[{ values: tracks.camera.dx, color: "var(--ink)" }, { values: tracks.camera.dy, color: "var(--dim)", dashed: true }]}
                  playhead={frame} onSeek={onSeek} />
      </div>

      <div>
        <div className="row spread">
          <h2 style={{ margin: 0 }}>raw and cleaned tracks</h2>
          <select style={{ width: "auto" }} value={lm} onChange={(e) => setLm(e.target.value)} aria-label="Landmark">
            {names.map((k) => <option key={k}>{k}</option>)}
          </select>
        </div>
        <LinePlot n={n} fps={fps} height={170} yLabel={`${lm} x on screen · px (raw grey, cleaned ink)`} yMin={Math.min(...raw.x.filter((v) => v !== null))}
                  series={[{ values: raw.x, color: "var(--dim)", width: 1 }, { values: clean.x, color: "var(--ink)" }]}
                  playhead={frame} onSeek={onSeek} />
        <LinePlot n={n} fps={fps} height={110} yMax={1} yLabel={`likelihood (cut-off ${a.params.min_likelihood})`}
                  series={[{ values: raw.p, color: "var(--ink)" }]} hline={{ y: a.params.min_likelihood, label: "" }}
                  playhead={frame} onSeek={onSeek} />
        <small className="dim">Cleaned = low-likelihood points removed, gaps up to {a.params.max_gap_frames} frames filled. Smoothing is applied after camera compensation.</small>
      </div>

      <div>
        <h2>why steps were left out</h2>
        {Object.keys(a.totals.rejected_by_reason).length === 0 ? <p className="dim">None.</p> : (
          <table><tbody>{Object.entries(a.totals.rejected_by_reason).map(([r, k]) => (
            <tr key={r}><td className="mono">{r}</td><td>{reason(r)}</td><td className="num">{k}</td></tr>))}
          </tbody></table>
        )}
      </div>
    </div>
  );
}
