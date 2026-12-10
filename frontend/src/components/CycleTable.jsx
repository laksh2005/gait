import { useState } from "react";
import { LIMB_COLOR, LIMB_LABEL, fmt, isAccepted, reason } from "../labels.js";

// One row per step cycle. Reviewers can accept or exclude a cycle with a reason and their name.
export default function CycleTable({ cycles, onSeek, onReview, readOnly }) {
  const [open, setOpen] = useState(null);
  if (!cycles.length) return <p className="dim">No steps to show.</p>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>step</th><th>strike</th><th>off</th><th>next</th><th>stance</th><th>swing</th><th>cycle</th>
            <th>duty</th><th>joint ROM</th><th>status</th>{!readOnly && <th />}
          </tr>
        </thead>
        <tbody>
          {cycles.map((c) => {
            const ok = isAccepted(c);
            const rom = Object.entries(c.joints || {}).find(([k, v]) => k.endsWith("_rom_deg") && v !== null);
            return [
              <tr key={c.cycle_id} className={`click ${ok ? "" : "rejected"}`} onClick={() => onSeek(c.strike_s)}>
                <td className="num"><span className="swatch" style={{ background: LIMB_COLOR[c.limb], marginRight: 6 }} />
                  <span title={LIMB_LABEL[c.limb]}>{c.cycle_id}</span></td>
                <td className="num">{fmt(c.strike_s, 3)}</td>
                <td className="num">{fmt(c.off_s, 3)}</td>
                <td className="num">{fmt(c.next_strike_s, 3)}</td>
                <td className="num">{ok ? fmt(c.stance_s, 3) : "—"}</td>
                <td className="num">{ok ? fmt(c.swing_s, 3) : "—"}</td>
                <td className="num">{ok ? fmt(c.cycle_s, 3) : "—"}</td>
                <td className="num">{ok ? fmt(c.duty_factor, 3) : "—"}</td>
                <td className="num">{ok && rom ? `${rom[0].replace("_rom_deg", "")} ${fmt(rom[1], 1)}°` : "—"}</td>
                <td>
                  <span className={`pill ${ok ? "ok" : "warn"}`}>{ok ? "used" : "left out"}</span>
                  {!ok && c.reject_reason && <small className="dim" style={{ display: "block" }}>{reason(c.reject_reason)}</small>}
                  {c.review?.decision && (
                    <small className="dim" style={{ display: "block" }}>
                      {c.review.decision === "accept" ? "accepted" : "excluded"} by {c.review.by}: “{c.review.reason}”
                    </small>
                  )}
                </td>
                {!readOnly && (
                  <td onClick={(e) => e.stopPropagation()}>
                    <button className="ghost" onClick={() => setOpen(open === c.cycle_id ? null : c.cycle_id)}>review</button>
                  </td>
                )}
              </tr>,
              open === c.cycle_id && !readOnly && (
                <tr key={`${c.cycle_id}-r`}>
                  <td colSpan={11}><ReviewForm cycle={c} onDone={() => setOpen(null)} onReview={onReview} /></td>
                </tr>
              ),
            ];
          })}
        </tbody>
      </table>
      <small className="dim">Durations in seconds; a dash means the step was left out, so its numbers are not used. Click a row to jump to it.</small>
    </div>
  );
}

function ReviewForm({ cycle, onReview, onDone }) {
  const [by, setBy] = useState(localStorage.reviewer || "");
  const [why, setWhy] = useState("");
  const [error, setError] = useState("");

  async function send(decision) {
    localStorage.reviewer = by;
    try {
      await onReview(cycle.cycle_id, { decision, reason: why, by });
      onDone();
    } catch (e) {
      setError(e.message);
    }
  }
  return (
    <div className="soft enter row">
      <input style={{ flex: "1 1 140px" }} placeholder="Your name" value={by} onChange={(e) => setBy(e.target.value)} aria-label="Reviewer name" />
      <input style={{ flex: "3 1 220px" }} placeholder="Reason (e.g. paw hidden behind handler)" value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Reason" />
      <button disabled={!by.trim() || !why.trim()} onClick={() => send("accept")}>Accept</button>
      <button disabled={!by.trim() || !why.trim()} onClick={() => send("exclude")}>Exclude</button>
      {error && <small className="problems">{error}</small>}
    </div>
  );
}
