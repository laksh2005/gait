import { fmt } from "../labels.js";

const METRIC = { stance_s: ["paw on the ground", "s"], swing_s: ["paw in the air", "s"],
  duty_factor: ["share of step on the ground", ""], stride_length_bl: ["stride length", " body lengths"] };
const pm = (v, m, d = 2) => (v === null ? "—" : `${fmt(v, d)} ± ${fmt(m, d)}`);

// Round 2: the dog compared with itself. Each value has a 95% margin; a difference is flagged only
// when it is bigger than its margin, and values from fewer than 3 strides are left empty with the reason.
export default function Comparison({ c }) {
  const phase = (p) => (p.value === null ? <span className="dim">{p.reason}</span> : `${pm(p.value, p.margin)} (n ${p.n})`);
  return (
    <>
      <div className="table-wrap"><table><tbody>
        <tr><td>strides per minute</td><td className="mono">{pm(c.cadence_strides_per_min.value, c.cadence_strides_per_min.margin, 0)}</td></tr>
        <tr><td>walking speed (body lengths / s)</td><td className="mono">{pm(c.speed_bl_per_s.value, c.speed_bl_per_s.margin)}</td></tr>
        <tr><td>front paws: right lands at this share of left's stride (0.5 = even)</td><td className="mono">{phase(c.limb_phase.front)}</td></tr>
        <tr><td>hind paws: same, 0 would mean both land together</td><td className="mono">{phase(c.limb_phase.hind)}</td></tr>
      </tbody></table></div>
      <div className="table-wrap" style={{ marginTop: 12 }}><table>
        <thead><tr><th>pair</th><th>measure</th><th>left</th><th>right</th><th>difference</th><th></th></tr></thead>
        <tbody>{c.left_right.map((r) => (
          <tr key={r.pair + r.metric}>
            <td>{r.pair}</td><td>{METRIC[r.metric][0]}</td>
            <td className="mono">{fmt(r.left)}</td><td className="mono">{fmt(r.right)}</td>
            <td className="mono">{pm(r.difference, r.margin)}</td>
            <td>{r.reason ? <small className="dim">{r.reason}</small> : r.flag
              ? <span className="pill warn"><span className="dot" />bigger than error</span>
              : <small className="dim">within error</small>}</td>
          </tr>))}
        </tbody></table></div>
      <small className="dim">Mean ± 95% margin, accepted steps only. Margins never go below the measurement error
        ({c.measurement_floor.event_timing_s}s timing, {c.measurement_floor.paw_position_bl} body length position). Compares this dog with itself; not a diagnosis.</small>
    </>
  );
}
