import { useCallback, useRef, useState } from "react";
import { LIMBS, LIMB_LABEL, fmt, isAccepted, reason } from "../labels.js";
import Comparison from "./Comparison.jsx";
import CycleTable from "./CycleTable.jsx";
import SpeedPlot from "./SpeedPlot.jsx";
import { AskBox, SummaryCard } from "./Summary.jsx";
import TechPanel from "./TechPanel.jsx";
import VideoOverlay from "./VideoOverlay.jsx";

const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);

// The report: plain language first, then video, plot and steps, with technical detail one click away.
export default function ReportView({ analysis: a, tracks, videoSrc, readOnly, summary, onReview, children }) {
  const video = useRef(null);
  const [frame, setFrame] = useState(0);
  const [tech, setTech] = useState(false);
  const fps = a.video.fps;
  const usable = a.verdict.status === "usable";
  const used = a.cycles.filter(isAccepted);
  const seekFrame = useCallback((f) => { if (video.current) { video.current.pause(); video.current.currentTime = (f + 0.5) / fps; } }, [fps]);
  const seekTime = (t) => seekFrame(Math.round(t * fps));

  return (
    <>
      <section className="enter">
        <div className={`card verdict ${usable ? "" : "warn"}`}>
          <div className="row spread">
            <span className={`pill ${usable ? "ok" : "warn"}`}><span className="dot" />
              {usable ? "usable recording" : "needs a clearer recording"}</span>
            <small className="dim mono">{a.clip_id} · v{a.version} · {a.video.duration_s}s · {a.video.fps} fps</small>
          </div>
          {usable ? (
            <p style={{ marginBottom: 0 }}>We could time <b>{a.totals.accepted}</b> of the <b>{a.totals.cycles_found}</b> steps
              we found. {a.totals.rejected > 0 && <>The other {a.totals.rejected} were left out because the video didn't show them clearly enough.</>}{" "}
              These numbers describe this video only and are not a diagnosis.</p>
          ) : (
            <>
              <p style={{ marginBottom: 6 }}>We couldn't measure walking reliably from this video, so this report shows no step timings.</p>
              <ul className="problems" style={{ marginTop: 0 }}>{a.verdict.reasons.map((r) => <li key={r}>{reason(r)}</li>)}</ul>
              <small className="dim">Works best: filmed from the side, whole dog and all four paws in view for several steps.</small>
            </>
          )}
        </div>
      </section>

      {usable && used.length > 0 && (
        <section className="enter stats">
          <div className="stat"><b>{a.totals.accepted}/{a.totals.cycles_found}</b><small>steps used</small></div>
          <div className="stat"><b>{fmt(mean(used.map((c) => c.stance_s)))}s</b><small>paw on the ground, per step</small></div>
          <div className="stat"><b>{fmt(mean(used.map((c) => c.cycle_s)))}s</b><small>one full step</small></div>
          <div className="stat"><b>{fmt(mean(used.map((c) => c.duty_factor)) * 100, 0)}%</b><small>of each step on the ground</small></div>
        </section>
      )}

      <section className="enter" style={{ display: "grid", gap: 12 }}>
        <SummaryCard id={a.analysis_id} version={a.version} initial={summary} readOnly={readOnly} key={`${a.version}-${a.totals.accepted}`} />
        {!readOnly && <AskBox id={a.analysis_id} version={a.version} />}
      </section>

      <section className="enter">
        <h2>video</h2>
        <VideoOverlay ref={video} src={videoSrc} tracks={tracks} fps={fps} minLikelihood={a.params.min_likelihood} onFrame={setFrame} />
        <small className="dim" style={{ display: "block", textAlign: "center", marginTop: 6 }}>
          frame <span className="mono">{frame}</span> · filled dots = confident landmarks · rings = paw on the ground</small>
      </section>

      {a.cycles.length > 0 && (
        <section className="enter">
          <h2>paw speed relative to the ground</h2>
          <SpeedPlot tracks={tracks} cycles={a.cycles} fps={fps} frame={frame} onSeek={seekFrame} />
        </section>
      )}

      <section className="enter">
        <div className="row spread"><h2>steps</h2>
          <small className="dim">{LIMBS.map((l) => `${LIMB_LABEL[l]} ${used.filter((c) => c.limb === l).length}/${a.cycles.filter((c) => c.limb === l).length}`).join(" · ")}</small>
        </div>
        <CycleTable cycles={a.cycles} onSeek={seekTime} onReview={onReview} readOnly={readOnly} />
      </section>

      {usable && a.comparison && (
        <section className="enter">
          <h2>left vs right, stride vs stride</h2>
          <Comparison c={a.comparison} />
        </section>
      )}

      {children}

      <section>
        <button onClick={() => setTech((t) => !t)} aria-expanded={tech}>{tech ? "Hide" : "Show"} technical detail</button>
        <div className={`collapse ${tech ? "open" : ""}`}>
          <div>{tech && <TechPanel analysis={a} tracks={tracks} frame={frame} onSeek={seekFrame} />}</div>
        </div>
      </section>
    </>
  );
}
