"""The gait pipeline: landmarks + video frames + params -> analysis JSON (brief section 7.1) and tracks for plots.

Steps: clean -> longest body segment -> camera motion -> ground-relative paw speed -> foot events
-> cycles -> quality gate -> metrics and joint ROM -> clip verdict.
"""
import time

import numpy as np

from . import camera, compare, events, metrics, quality
from .clean import INTERP, LOW, OK, clean_track, longest_run, smooth
from .landmarks import JOINTS, LANDMARK_MAP, LIMB_CODE, LIMBS, UNAVAILABLE_JOINTS, limb_point, paw
from .params import Params, derive, to_dict
from .pose import to_arrays

BODY = ["neck_base", "tail_base"]


def _dog_boxes(arrays: dict, min_p: float, n: int) -> list:
    """Bounding box of confident landmarks per frame, padded 10%; used to mask the dog out of camera tracking."""
    pts = np.stack([a for a in arrays.values()])  # (K, T, 3)
    boxes = []
    for t in range(n):
        good = pts[:, t][pts[:, t, 2] >= min_p * 0.5]
        if len(good) < 3:
            boxes.append(boxes[-1] if boxes else None)
            continue
        x0, y0 = good[:, :2].min(0)
        x1, y1 = good[:, :2].max(0)
        pad_x, pad_y = 0.1 * (x1 - x0) + 10, 0.1 * (y1 - y0) + 10
        boxes.append((x0 - pad_x, y0 - pad_y, x1 + pad_x, y1 + pad_y))
    return boxes


def run(rows: list[dict], frames, video: dict, params: Params) -> tuple[dict, dict]:
    """rows: raw landmark rows. frames: iterable of BGR frames. video: {fps, width, height, n_frames}.
    Returns (analysis, tracks). analysis holds no clip/source ids; the caller adds those."""
    timings, t0 = {}, time.perf_counter()
    fps, n = video["fps"], video["n_frames"]
    d = derive(params, fps)
    arrays = to_arrays(rows, n)
    missing = [k for k in BODY + [paw(l) for l in LIMBS] if k not in arrays]
    if missing:
        raise ValueError(f"landmark file is missing required landmarks: {', '.join(missing)}")

    # 1. Clean every landmark (confidence cut-off, short-gap interpolation; long gaps flagged LOW).
    clean = {k: clean_track(a, params.min_likelihood, d["max_gap_frames"]) for k, a in arrays.items()}
    body_ok = np.all([clean[k][1] != LOW for k in BODY], axis=0)
    w0, w1 = longest_run(body_ok)  # paper: keep the longest continuous segment
    timings["clean_s"] = time.perf_counter() - t0

    # 2. Camera motion, then all points in ground (frame-0) coordinates.
    t1 = time.perf_counter()
    cam = camera.estimate(frames, _dog_boxes(arrays, params.min_likelihood, n), params.camera_min_inliers)
    if len(cam["A"]) != n:
        raise ValueError(f"video has {len(cam['A'])} frames but the landmark file covers {n}")
    timings["camera_s"] = time.perf_counter() - t1

    t2 = time.perf_counter()
    needed = BODY + [limb_point(l, part) for l in LIMBS for part in ("paw", "thai", "knee")]
    world, img_smooth = {}, {}
    for k in needed:
        if k in clean:
            xy = clean[k][0]
            world[k] = np.full((n, 2), np.nan)
            img_smooth[k] = np.full((n, 2), np.nan)
            if w1 - w0 > 0:
                seg = slice(w0, w1)
                world[k][seg] = smooth(camera.to_reference(cam["to_ref"][seg], xy[seg]), fps,
                                       d["median_window_frames"], d["lowpass_hz_used"])
                img_smooth[k][seg] = smooth(xy[seg], fps, d["median_window_frames"], d["lowpass_hz_used"])

    body_len_world = np.linalg.norm(world["tail_base"] - world["neck_base"], axis=1)
    body_len_img = np.linalg.norm(img_smooth["tail_base"] - img_smooth["neck_base"], axis=1)
    bl = float(np.nanmedian(body_len_world)) if w1 > w0 else float("nan")
    if not bl > 1:  # neck and tail overlap: no body length to scale by, nothing can be measured
        w1 = w0
    leg = np.nanmedian([np.linalg.norm(img_smooth[limb_point(l, "thai")] - img_smooth[paw(l)], axis=1)
                        for l in LIMBS if limb_point(l, "thai") in img_smooth], axis=0)
    side = np.zeros(n, bool)
    side[w0:w1] = quality.side_view_frames(img_smooth["neck_base"][w0:w1], img_smooth["tail_base"][w0:w1],
                                           leg[w0:w1], params.side_view_min_ratio)
    side_fraction = float(side[w0:w1].mean()) if w1 > w0 else 0.0

    # 3. Ground-relative paw speed (body lengths per second), foot events and cycles per limb.
    speed, contact, cycles = {}, {}, []
    for limb in LIMBS:
        sp = np.full(n, np.nan)
        con = np.zeros(n, bool)
        if w1 - w0 >= 3:
            v = np.gradient(world[paw(limb)][w0:w1], axis=0) * fps
            sp[w0:w1] = np.linalg.norm(v, axis=1) / bl
            con[w0:w1] = events.contact(sp[w0:w1], params.contact_speed_bl_per_s,
                                        d["min_stance_frames"], d["min_swing_frames"])
        speed[limb], contact[limb] = sp, con
        strikes, offs = events.events(con[w0:w1]) if w1 > w0 else ([], [])
        other = paw(limb.replace("left", "right") if "left" in limb else limb.replace("right", "left"))
        ctx = {"paw_img": clean[paw(limb)][0], "paw_flags": clean[paw(limb)][1], "other_paw_img": clean[other][0],
               "body_len_img": body_len_img, "side": side, "cam_ok": cam["ok"],
               "width": video["width"], "height": video["height"]}
        for i, (s, o, nx) in enumerate(events.cycles(strikes, offs), start=1):
            s, o, nx = s + w0, o + w0, nx + w0
            reason = quality.review_cycle(s, nx, ctx, params, fps)
            cyc = {"cycle_id": f"{LIMB_CODE[limb]}-{i}", "limb": limb, **metrics.cycle_metrics(s, o, nx, fps),
                   "accepted": reason is None, "reject_reason": reason,
                   # paw travel over one stride in the ground frame, in body lengths (no cm)
                   "stride_length_bl": round(float(np.linalg.norm(world[paw(limb)][nx] - world[paw(limb)][s])) / bl, 3),
                   "frames": [s, o, nx]}
            cycles.append(cyc)
    quality.mark_outliers(cycles, params.outlier_mad_k)
    for cyc in cycles:
        cyc["joints"] = _joints(cyc, img_smooth, clean, params) if cyc["accepted"] else {}
        cyc["review"] = {"decision": None, "reason": None, "by": None, "at": None}
    timings["events_metrics_s"] = time.perf_counter() - t2

    accepted = sum(c["accepted"] for c in cycles)
    v = quality.verdict(w1 - w0, fps, side_fraction, float(cam["ok"][w0:w1].mean()) if w1 > w0 else 0.0,
                        accepted, params)
    if "not_side_view" in v["reasons"]:
        cycles = []  # never report gait metrics from a view that is not a side view

    contact_px = params.contact_speed_bl_per_s * bl / fps if bl == bl else None
    analysis = {
        "video": {"fps": fps, "width": video["width"], "height": video["height"], "duration_s": round(n / fps, 3)},
        "params": {**to_dict(params), **d,
                   "contact_speed_px_per_frame": round(contact_px, 2) if contact_px else None,
                   "contact_speed_px_per_frame_note": "derived: contact_speed_bl_per_s x median body length (px, ground frame) / fps",
                   "body_length_px": round(bl, 1) if bl == bl else None},
        "camera_motion": camera.summary(cam),
        "landmark_map": LANDMARK_MAP,
        "segment": {"start_s": round(w0 / fps, 3), "end_s": round(w1 / fps, 3),
                    "side_view_fraction": round(side_fraction, 3)},
        "verdict": v,
        "cycles": cycles,
        "totals": totals(cycles),
        "comparison": compare.compare([c for c in cycles if is_accepted(c)], fps),
        "timings_s": {k: round(x, 3) for k, x in timings.items()},
    }
    tracks = _tracks(arrays, clean, speed, contact, cam, (w0, w1), params)
    return analysis, tracks


def _joints(cyc: dict, img_smooth: dict, clean: dict, params: Params) -> dict:
    """ROM per joint, only when all three landmarks are reliable (not low-confidence, not interpolated)
    in every frame of the cycle; otherwise null with the reason."""
    s, _, nx = cyc["frames"]
    group = "front" if cyc["limb"].startswith("front") else "back"
    out = {}
    for joint, parts in JOINTS[group].items():
        names = [limb_point(cyc["limb"], p) for p in parts]
        reason = None
        for name in names:
            if name not in clean:
                reason = f"{name} not produced by the pose model"
                break
            bad = int(np.sum(clean[name][1][s:nx + 1] != OK))
            if bad:
                reason = f"{name} likelihood below {params.min_likelihood} in {bad} of {nx - s + 1} frames"
                break
        if reason is None:
            ang = metrics.joint_angle(*(img_smooth[nm][s:nx + 1] for nm in names))
            out[f"{joint}_rom_deg"] = round(metrics.range_of_motion(ang), 1)
            out[f"{joint}_unavailable_reason"] = None
        else:
            out[f"{joint}_rom_deg"] = None
            out[f"{joint}_unavailable_reason"] = reason
    for joint, why in UNAVAILABLE_JOINTS[group].items():
        out[f"{joint}_rom_deg"] = None
        out[f"{joint}_unavailable_reason"] = why
    return out


def totals(cycles: list[dict]) -> dict:
    """Counts after the quality gate and any reviewer decisions (a reviewer decision overrides the gate)."""
    acc = [c for c in cycles if is_accepted(c)]
    by_reason: dict[str, int] = {}
    for c in cycles:
        if not is_accepted(c):
            r = "excluded_by_reviewer" if c["review"]["decision"] == "exclude" else c["reject_reason"]
            by_reason[r] = by_reason.get(r, 0) + 1
    return {"cycles_found": len(cycles), "accepted": len(acc), "rejected": len(cycles) - len(acc),
            "rejected_by_reason": by_reason}


def is_accepted(c: dict) -> bool:
    decision = c["review"]["decision"]
    return c["accepted"] if decision is None else decision == "accept"


def _tracks(arrays, clean, speed, contact, cam, window, params) -> dict:
    """Per-frame series for the overlay, plots and technical view (not part of the 7.1 contract)."""
    def r(a, nd=1):
        return [None if not np.isfinite(v) else round(float(v), nd) for v in a]
    return {
        "window": list(window),
        "contact_threshold_bl_per_s": params.contact_speed_bl_per_s,
        "raw": {k: {"x": r(a[:, 0]), "y": r(a[:, 1]), "p": r(a[:, 2], 3)} for k, a in arrays.items()},
        "clean": {k: {"x": r(xy[:, 0]), "y": r(xy[:, 1]), "flag": [int(f) for f in fl]} for k, (xy, fl) in clean.items()},
        "paw_speed_bl_per_s": {l: r(s, 3) for l, s in speed.items()},
        "contact": {l: [int(x) for x in c] for l, c in contact.items()},
        "camera": {"dx": r(cam["A"][:, 0, 2], 2), "dy": r(cam["A"][:, 1, 2], 2),
                   "inliers": [int(i) for i in cam["inliers"]], "ok": [bool(o) for o in cam["ok"]]},
    }


def contract(analysis: dict, analysis_id: str, version: int, clip_id: str | None, source: dict) -> dict:
    """The brief's section 7.1 shape: its field names first, extra fields after."""
    return {"analysis_id": analysis_id, "version": version, "clip_id": clip_id, "source": source, **analysis}


def with_reviews(result: dict, reviews: list[dict]) -> dict:
    """Apply the latest reviewer decision per cycle, then recount and re-check the minimum-cycles rule.
    The stored version is never changed; this runs on every read."""
    out = {**result, "cycles": [dict(c) for c in result["cycles"]]}
    latest = {r["cycle_id"]: r for r in reviews}  # reviews come oldest first, so the last one wins
    for c in out["cycles"]:
        r = latest.get(c["cycle_id"])
        if r:
            c["review"] = {"decision": r["decision"], "reason": r["reason"], "by": r["by_name"], "at": r["at"]}
    out["totals"] = totals(out["cycles"])
    out["comparison"] = compare.compare([c for c in out["cycles"] if is_accepted(c)], result["video"]["fps"])
    reasons = [r for r in result["verdict"]["reasons"] if r != "too_few_reliable_cycles"]
    if out["cycles"] and out["totals"]["accepted"] < result["params"]["min_accepted_cycles"]:
        reasons.append("too_few_reliable_cycles")
    elif not out["cycles"] and "too_few_reliable_cycles" in result["verdict"]["reasons"]:
        reasons.append("too_few_reliable_cycles")
    out["verdict"] = {"status": "usable" if not reasons else "needs_clearer_recording", "reasons": reasons}
    return out
