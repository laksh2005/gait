"""The dog compared with itself: left vs right, stride vs stride, cadence, speed and limb phase.

Uses accepted cycles only. Every value is {value, margin, n, reason}:
- margin is a 95% margin: the larger of the statistical one (t x SD / sqrt(n), Student's t because n is small)
  and a measurement floor
  (2 frames for event timing, 0.1 body length for paw position);
- value is null, with a reason, when fewer than MIN_STRIDES strides are available.
A left-right difference is flagged only when it is bigger than its margin. No cm, no clinical thresholds.
"""
import numpy as np
from scipy.stats import t as student_t

MIN_STRIDES = 3
EVENT_FRAMES = 2  # random event-timing error after the constant strike lag (validation/clip_A_events.md)
POSITION_BL = 0.1  # planted paw still drifts ~0.05 BL per stance after camera compensation (validation/camera_check.md)
def _t(n: int) -> float:
    return float(student_t.ppf(0.975, n - 1))


PAIRS = {"front": ("front_left", "front_right"), "hind": ("back_left", "back_right")}
SIDE_METRICS = ["stance_s", "swing_s", "duty_factor", "stride_length_bl"]


def stat(xs: list, floor: float) -> dict:
    xs = [x for x in xs if x is not None]
    if len(xs) < MIN_STRIDES:
        return {"value": None, "margin": None, "n": len(xs), "reason": f"only {len(xs)} measured strides, need {MIN_STRIDES}"}
    sd = float(np.std(xs, ddof=1))
    return {"value": round(float(np.mean(xs)), 3), "margin": round(max(_t(len(xs)) * sd / np.sqrt(len(xs)), floor), 3),
            "n": len(xs), "reason": None}


def _floors(fps: float, cycle_s: float) -> dict:
    t = EVENT_FRAMES / fps
    return {"stance_s": t, "swing_s": t, "cycle_s": t, "duty_factor": t / cycle_s, "stride_length_bl": POSITION_BL,
            "speed_bl_per_s": POSITION_BL / cycle_s}


def _variability(cycles: list, floor: float) -> dict:
    """Stride-to-stride variability: coefficient of variation of stride duration (SD / mean)."""
    xs = [c["cycle_s"] for c in cycles]
    if len(xs) < MIN_STRIDES:
        return {"value": None, "margin": None, "n": len(xs), "reason": f"only {len(xs)} measured strides, need {MIN_STRIDES}"}
    cv = float(np.std(xs, ddof=1) / np.mean(xs))
    # SE of a CV is about CV / sqrt(2(n-1)); the floor is the 2-frame timing error relative to the stride
    return {"value": round(cv, 3), "margin": round(max(_t(len(xs)) * cv / np.sqrt(2 * (len(xs) - 1)), floor / np.mean(xs)), 3),
            "n": len(xs), "reason": None}


def _phase(left: list, right: list, floor: float) -> dict:
    """When the right paw lands, as a fraction of the left limb's stride (0.5 = strictly alternating, 0 = together).
    Averaged on a circle so 0.02 and 0.98 (both 'together') do not average to 0.5."""
    strikes = sorted({c["strike_s"] for c in right} | {c["next_strike_s"] for c in right})
    ph = [(t - c["strike_s"]) / c["cycle_s"] for c in left for t in strikes if c["strike_s"] <= t < c["next_strike_s"]]
    if len(ph) < MIN_STRIDES:
        return {"value": None, "margin": None, "n": len(ph), "reason": f"only {len(ph)} strides with both paws measured, need {MIN_STRIDES}"}
    m = float(np.angle(np.mean(np.exp(2j * np.pi * np.array(ph)))) / (2 * np.pi) % 1)
    d = (np.array(ph) - m + 0.5) % 1 - 0.5
    sd = float(np.sqrt(np.sum(d ** 2) / (len(ph) - 1)))
    return {"value": round(m, 3), "margin": round(max(_t(len(ph)) * sd / np.sqrt(len(ph)), floor), 3), "n": len(ph), "reason": None}


def compare(accepted: list[dict], fps: float) -> dict:
    by_limb = {l: [c for c in accepted if c["limb"] == l] for p in PAIRS.values() for l in p}
    mean_cycle = float(np.mean([c["cycle_s"] for c in accepted])) if accepted else 1.0
    fl = _floors(fps, mean_cycle)

    per_limb = {}
    for limb, cs in by_limb.items():
        per_limb[limb] = {m: stat([c.get(m) for c in cs], fl[m]) for m in ["cycle_s"] + SIDE_METRICS}
        per_limb[limb]["stride_cv"] = _variability(cs, fl["cycle_s"])

    left_right = []
    for pair, (l, r) in PAIRS.items():
        for m in SIDE_METRICS:
            a, b = per_limb[l][m], per_limb[r][m]
            row = {"pair": pair, "metric": m, "left": a["value"], "right": b["value"], "difference": None,
                   "margin": None, "flag": False, "reason": a["reason"] or b["reason"]}
            if row["reason"] is None:
                diff = a["value"] - b["value"]
                margin = float(np.hypot(a["margin"], b["margin"]))
                row.update(difference=round(diff, 3), margin=round(margin, 3), flag=abs(diff) > margin)
            left_right.append(row)

    cadence = stat([60 / c["cycle_s"] for c in accepted], 60 * fl["cycle_s"] / mean_cycle ** 2)
    speed = stat([c["stride_length_bl"] / c["cycle_s"] for c in accepted if c.get("stride_length_bl") is not None],
                 fl["speed_bl_per_s"])
    return {
        "method": "accepted cycles only; value = mean, margin = max(t(0.975, n-1) x SD / sqrt(n), measurement floor); "
                  f"null below {MIN_STRIDES} strides; a left-right difference is flagged only when |difference| > margin",
        "measurement_floor": {"event_timing_s": round(fl["stance_s"], 3), "paw_position_bl": POSITION_BL},
        "cadence_strides_per_min": cadence,
        "speed_bl_per_s": speed,
        "per_limb": per_limb,
        "left_right": left_right,
        "limb_phase": {pair: _phase(by_limb[l], by_limb[r], fl["stance_s"] / mean_cycle) for pair, (l, r) in PAIRS.items()},
    }
