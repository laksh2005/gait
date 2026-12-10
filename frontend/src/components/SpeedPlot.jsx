import { useState } from "react";
import { LIMBS, LIMB_COLOR, LIMB_LABEL, isAccepted } from "../labels.js";
import LinePlot from "./LinePlot.jsx";

// Paw speed relative to the ground (body lengths per second), with the contact threshold and foot events.
// Filled triangles: events of accepted steps. Hollow: rejected steps.
export default function SpeedPlot({ tracks, cycles, fps, frame, onSeek }) {
  const [shown, setShown] = useState(() => new Set(LIMBS));
  const n = tracks.contact.front_left.length;
  const markers = cycles.filter((c) => shown.has(c.limb)).flatMap((c) => {
    const [s, o] = c.frames, faded = !isAccepted(c), color = LIMB_COLOR[c.limb];
    return [
      { frame: s, shape: "strike", color, faded, title: `${c.cycle_id} foot-strike ${c.strike_s}s` },
      { frame: o, shape: "off", color, faded, title: `${c.cycle_id} foot-off ${c.off_s}s` },
    ];
  });
  const [w0, w1] = tracks.window;
  const toggle = (l) => setShown((s) => { const t = new Set(s); t.has(l) ? t.delete(l) : t.add(l); return t; });

  return (
    <div>
      <div className="legend" style={{ marginBottom: 8 }}>
        {LIMBS.map((l) => (
          <button key={l} className={`ghost ${shown.has(l) ? "on" : ""}`} onClick={() => toggle(l)} aria-pressed={shown.has(l)}>
            <span className="swatch" style={{ background: LIMB_COLOR[l], opacity: shown.has(l) ? 1 : 0.3 }} />{LIMB_LABEL[l]}
          </button>
        ))}
      </div>
      <LinePlot n={n} fps={fps} height={220} yLabel="paw speed over ground · body lengths/s"
                yMax={Math.max(4, tracks.contact_threshold_bl_per_s * 3)}
                series={LIMBS.filter((l) => shown.has(l)).map((l) => ({ values: tracks.paw_speed_bl_per_s[l], color: LIMB_COLOR[l] }))}
                hline={{ y: tracks.contact_threshold_bl_per_s, label: `contact below ${tracks.contact_threshold_bl_per_s}` }}
                shade={[[0, w0], [w1, n - 1]].filter(([a, b]) => b > a)}
                markers={markers} playhead={frame} onSeek={onSeek} />
      <small className="dim">▼ foot-strike · ▲ foot-off · hollow = step left out · grey = outside the tracked segment. Click to seek.</small>
    </div>
  );
}
