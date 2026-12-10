"""Quality gate: per-cycle rejection with a machine-readable reason, and the clip-level verdict.

The paper's authors screened cycles by hand. Here every rule is explicit, and a cycle is accepted only
when none of them fire. Reasons are checked in a fixed order, so each cycle carries one reason: the first that applies.
"""
import numpy as np

from .clean import INTERP, LOW, longest_run

CYCLE_REASONS = ["out_of_frame", "not_side_view", "camera_motion_unreliable", "occluded", "low_confidence",
                 "excess_interpolation", "marker_switch", "impossible_duration", "outlier"]
VERDICT_REASONS = ["dog_not_tracked", "not_side_view", "camera_motion_unreliable", "too_few_reliable_cycles"]


def side_view_frames(neck: np.ndarray, tail: np.ndarray, leg_len: np.ndarray, min_ratio: float) -> np.ndarray:
    """A frame is a side view when the neck-to-tail axis is long and near horizontal compared with leg length.
    Walking towards or away from the camera, neck and tail overlap on screen, so the ratio falls towards 0."""
    d = tail - neck
    horizontal = np.abs(d[:, 0])
    near_level = np.abs(d[:, 1]) < np.tan(np.radians(35)) * horizontal
    return (horizontal / np.maximum(leg_len, 1e-6) >= min_ratio) & near_level


def review_cycle(s: int, nxt: int, c: dict, p, fps: float) -> str | None:
    """First reason this cycle (frames s..nxt inclusive) is unreliable, or None.

    c holds per-frame arrays for this limb: paw_img (T,2), paw_flags, other_paw_img (T,2), body_len_img,
    side (bool), cam_ok (bool), and frame width/height. Frames are indices into the clip.
    """
    sl = slice(s, nxt + 1)
    x, y = c["paw_img"][sl, 0], c["paw_img"][sl, 1]
    m = p.edge_margin_px
    if np.any((x < m) | (y < m) | (x > c["width"] - m) | (y > c["height"] - m)):
        return "out_of_frame"
    if np.mean(c["side"][sl]) < 0.8:
        return "not_side_view"
    if not np.all(c["cam_ok"][sl]):
        return "camera_motion_unreliable"
    flags = c["paw_flags"][sl]
    low = flags == LOW
    if low.any():
        a, b = longest_run(low)
        return "occluded" if b - a >= 3 else "low_confidence"  # a sustained run of low confidence = paw hidden
    if np.mean(flags == INTERP) > p.max_interp_fraction:
        return "excess_interpolation"
    bl = np.median(c["body_len_img"][sl])
    jumps = np.linalg.norm(np.diff(c["paw_img"][sl], axis=0), axis=1)
    merged = np.linalg.norm(c["paw_img"][sl] - c["other_paw_img"][sl], axis=1) < p.paw_merge_bl * bl
    a, b = longest_run(merged)
    # Near and far paws legitimately cross on screen every stride, briefly. Both labels sitting on one paw
    # for a quarter of the cycle or more means the model has collapsed or swapped them.
    if np.any(jumps > p.marker_jump_bl_per_frame * bl) or b - a >= max(3, 0.25 * (nxt - s)):
        return "marker_switch"
    cycle_s = (nxt - s) / fps
    if not p.min_cycle_s <= cycle_s <= p.max_cycle_s:
        return "impossible_duration"
    return None


def mark_outliers(cycles: list[dict], k: float) -> None:
    """Reject accepted cycles whose duration is far from the median of all accepted cycles of this pass
    (median absolute deviation, robust to the outliers it is looking for). Needs at least 4 cycles."""
    acc = [c for c in cycles if c["accepted"]]
    if len(acc) < 4:
        return
    d = np.array([c["cycle_s"] for c in acc])
    mad = 1.4826 * np.median(np.abs(d - np.median(d)))
    if mad == 0:
        return
    for c in acc:
        if abs(c["cycle_s"] - np.median(d)) > k * mad:
            c["accepted"], c["reject_reason"] = False, "outlier"


def verdict(window_frames: int, fps: float, side_fraction: float, cam_ok_fraction: float, accepted: int, p) -> dict:
    reasons = []
    if window_frames < 2 * p.min_cycle_s * fps:
        reasons.append("dog_not_tracked")
    if side_fraction < p.side_view_min_fraction:
        reasons.append("not_side_view")
    if cam_ok_fraction < 0.7:
        reasons.append("camera_motion_unreliable")
    if accepted < p.min_accepted_cycles:
        reasons.append("too_few_reliable_cycles")
    return {"status": "usable" if not reasons else "needs_clearer_recording", "reasons": reasons}
