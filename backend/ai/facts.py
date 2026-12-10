"""The only thing the LLM sees: a small set of facts taken from one analysis version (after reviews).

When the clip is not usable, no gait numbers are included at all, so none can be written.
"""
import statistics

from gait.pipeline import is_accepted

REASON_TEXT = {
    "occluded": "a paw was hidden for part of the step (for example behind the handler)",
    "out_of_frame": "a paw was outside the picture",
    "low_confidence": "the tracker was not confident where a paw was",
    "marker_switch": "the tracker mixed up the left and right paws",
    "excess_interpolation": "too much of the step had to be filled in",
    "impossible_duration": "the step timing was not physically plausible",
    "outlier": "the step was very different from the others in this video",
    "camera_motion_unreliable": "the camera moved too much to measure against the ground",
    "not_side_view": "the dog was not filmed from the side",
    "excluded_by_reviewer": "a reviewer left it out",
    "dog_not_tracked": "the dog was not tracked for long enough",
    "too_few_reliable_cycles": "too few steps could be measured reliably",
}


def _mean(values, nd):
    return round(statistics.fmean(values), nd) if values else None


def build(analysis: dict) -> dict:
    cycles = analysis["cycles"]
    usable = analysis["verdict"]["status"] == "usable"
    totals = analysis["totals"]
    facts = {
        "verdict": analysis["verdict"]["status"],
        "verdict_reasons": [REASON_TEXT.get(r, r) for r in analysis["verdict"]["reasons"]],
        "video_seconds": analysis["video"]["duration_s"],
        "steps_found": totals["cycles_found"],
        "steps_used": totals["accepted"],
        "steps_left_out": totals["rejected"],
        "left_out_reasons": {REASON_TEXT.get(r, r): n for r, n in totals["rejected_by_reason"].items()},
        "limits": ["describes this one video only", "the video has no known scale, so no real-world distances",
                   "measures step timing, not a medical assessment"],
    }
    if not usable:
        return facts
    acc = [c for c in cycles if is_accepted(c)]
    facts["all_legs"] = _summary(acc)
    facts["per_leg"] = {}
    for limb in ("front_left", "front_right", "back_left", "back_right"):
        mine = [c for c in cycles if c["limb"] == limb]
        if mine:
            used = [c for c in mine if is_accepted(c)]
            facts["per_leg"][limb.replace("_", " ")] = {"steps_found": len(mine), "steps_used": len(used), **_summary(used)}
    return facts


def _summary(cycles: list[dict]) -> dict:
    if not cycles:
        return {}
    out = {
        "mean_paw_on_ground_s": _mean([c["stance_s"] for c in cycles], 2),
        "mean_paw_in_air_s": _mean([c["swing_s"] for c in cycles], 2),
        "mean_step_cycle_s": _mean([c["cycle_s"] for c in cycles], 2),
        "mean_duty_factor_percent": _mean([c["duty_factor"] * 100 for c in cycles], 0),
    }
    joints = {}
    for c in cycles:
        for k, v in c.get("joints", {}).items():
            if k.endswith("_rom_deg") and v is not None:
                joints.setdefault(k.replace("_rom_deg", "_range_of_motion_deg"), []).append(v)
    out.update({k: _mean(v, 0) for k, v in joints.items()})
    return out
