"""Tests for the gait pipeline's core calculations, run on the real code paths."""
import numpy as np
import pytest

import synth
from gait import camera, events, metrics, pipeline
from gait.clean import INTERP, LOW, OK, clean_track, longest_run
from gait.params import Params, derive, from_dict


@pytest.fixture(scope="module")
def synthetic_run():
    return pipeline.run(synth.landmarks(), synth.frames(), synth.VIDEO, Params())


# --- angle, duty factor, ROM -------------------------------------------------------------------------

def test_joint_angle_known_values():
    j = np.array([[0.0, 0.0]])
    assert metrics.joint_angle([[1, 0]], j, [[0, 1]])[0] == pytest.approx(90)
    assert metrics.joint_angle([[1, 0]], j, [[-1, 0]])[0] == pytest.approx(180)
    assert metrics.joint_angle([[1, 0]], j, [[1, 1]])[0] == pytest.approx(45)


def test_joint_angle_unchanged_by_camera_pan_rotation_and_zoom():
    rng = np.random.default_rng(1)
    p, j, d = rng.random((3, 20, 2)) * 100
    rot = np.array([[np.cos(0.3), -np.sin(0.3)], [np.sin(0.3), np.cos(0.3)]]) * 1.7
    move = lambda a: a @ rot.T + [40, -12]  # noqa: E731
    assert np.allclose(metrics.joint_angle(p, j, d), metrics.joint_angle(move(p), move(j), move(d)))


def test_duty_factor_and_cycle_metrics():
    m = metrics.cycle_metrics(strike=12, off=25, next_strike=34, fps=30)
    assert m["stance_s"] == pytest.approx(0.433, abs=1e-3)
    assert m["swing_s"] == pytest.approx(0.3, abs=1e-3)
    assert m["cycle_s"] == pytest.approx(0.733, abs=1e-3)
    assert m["duty_factor"] == pytest.approx(13 / 22, abs=1e-3)
    assert metrics.duty_factor(0.3, 0.5) == pytest.approx(0.6)
    with pytest.raises(ValueError):
        metrics.duty_factor(0.3, 0)
    assert metrics.range_of_motion(np.array([100, 130, 95.5])) == pytest.approx(34.5)


# --- gap handling and thresholds scaling with frame rate ------------------------------------------------

def test_short_gaps_interpolated_long_gaps_flagged():
    xyp = np.column_stack([np.arange(20.0), np.zeros(20), np.full(20, 0.9)])
    xyp[5:7, 2] = 0.1  # 2-frame gap: interpolated
    xyp[10:15, 2] = 0.1  # 5-frame gap: too long, flagged LOW
    xyp[5:7, 0] = 999
    xy, flags = clean_track(xyp, min_likelihood=0.6, max_gap_frames=3)
    assert list(flags[5:7]) == [INTERP, INTERP] and np.allclose(xy[5:7, 0], [5, 6])
    assert all(flags[10:15] == LOW) and flags[9] == OK
    assert longest_run(flags != LOW) == (0, 10)


def test_frame_thresholds_scale_with_fps():
    p = Params()
    at30, at120 = derive(p, 30), derive(p, 120)
    assert at30["max_gap_frames"] == 3 and at120["max_gap_frames"] == 12
    assert at30["median_window_frames"] % 2 == 1 and at120["median_window_frames"] > at30["median_window_frames"]
    assert derive(Params(lowpass_hz=18), 30)["lowpass_hz_used"] == 12  # 18 Hz impossible at 30 FPS
    assert derive(Params(lowpass_hz=18), 120)["lowpass_hz_used"] == 18


def test_params_validation():
    assert from_dict({"lowpass_hz": "8"}).lowpass_hz == 8.0
    for bad in [{"nope": 1}, {"lowpass_hz": -1}, {"min_likelihood": 1.5}, {"lowpass_hz": "x"}]:
        with pytest.raises(ValueError):
            from_dict(bad)


# --- camera motion compensation -------------------------------------------------------------------------

def test_camera_motion_recovers_known_pan():
    boxes = [None] * synth.N
    cam = camera.estimate(synth.frames(), boxes, min_inliers=15)
    assert np.allclose(cam["A"][:-1, 0, 2], -synth.PAN, atol=0.3)  # background moves left as the camera pans right
    assert np.allclose(cam["A"][:-1, 1, 2], 0, atol=0.3)
    assert cam["ok"].all()


def test_planted_paw_still_after_compensation_not_before(synthetic_run):
    analysis, tracks = synthetic_run
    stance = list(range(10, 24))  # back_left paw is planted in frames 8..25
    img_x = np.array(tracks["clean"]["back_left_paw"]["x"])[stance]
    assert np.all(np.abs(np.diff(img_x) + synth.PAN) < 0.5)  # moves on screen at the pan speed...
    ground_speed = np.array(tracks["paw_speed_bl_per_s"]["back_left"])[stance[2:-2]]
    screen_speed_bl = synth.PAN * synth.FPS / synth.BODY_LEN
    assert ground_speed.max() < 0.25 * Params().contact_speed_bl_per_s < screen_speed_bl  # ...but is still on the ground


# --- event timing ------------------------------------------------------------------------------------

def test_contact_removes_single_frame_noise():
    speed = np.array([2, 2, 0.1, 2, 2, 0.1, 0.1, 0.1, 0.1, 2, 2, 2.0])
    c = events.contact(speed, threshold=0.6, min_stance_frames=3, min_swing_frames=2)
    assert c.tolist() == [False] * 5 + [True] * 4 + [False] * 3
    assert events.events(c) == ([5], [9])


def test_cycles_need_one_foot_off_between_strikes():
    assert events.cycles([0, 30, 60], [18, 48]) == [(0, 18, 30), (30, 48, 60)]
    assert events.cycles([0, 30], []) == []


def test_detected_events_match_ground_truth(synthetic_run):
    analysis, _ = synthetic_run
    for limb in ["front_right", "back_left", "back_right"]:
        detected = [c["frames"][0] for c in analysis["cycles"] if c["limb"] == limb]
        truth = synth.expected_strikes(limb)
        assert detected and all(min(abs(d - t) for t in truth) <= 1 for d in detected)
    for c in analysis["cycles"]:
        if c["accepted"]:
            assert c["cycle_s"] == pytest.approx(1.0, abs=0.05)
            assert c["duty_factor"] == pytest.approx(0.6, abs=0.05)


def test_contact_threshold_scales_with_dog_size():
    """A dog twice as large on screen gives the same events: the threshold is in body lengths, not pixels."""
    rows = synth.landmarks()
    big = [dict(r) for r in rows]
    a1, _ = pipeline.run(rows, synth.frames(), synth.VIDEO, Params())
    for r in big:  # scale the dog about its own centre, keep camera motion identical
        r["x_px"], r["y_px"] = 480 + (r["x_px"] - 480) * 2, 600 + (r["y_px"] - 600) * 2
    video = {**synth.VIDEO, "width": 4000, "height": 4000}
    a2, _ = pipeline.run(big, synth.frames(), video, Params())
    assert a2["params"]["contact_speed_px_per_frame"] == pytest.approx(2 * a1["params"]["contact_speed_px_per_frame"], rel=0.05)


# --- quality gate -----------------------------------------------------------------------------------

def _rows_with(fn):
    rows = synth.landmarks()
    for r in rows:
        fn(r)
    return rows


def test_low_likelihood_paw_rejects_cycle_and_nulls_nothing_else():
    def hide(r):
        if r["landmark"] == "back_left_paw" and 45 <= r["frame"] < 52:
            r["likelihood"] = 0.1
    a, _ = pipeline.run(_rows_with(hide), synth.frames(), synth.VIDEO, Params())
    bl2 = next(c for c in a["cycles"] if c["limb"] == "back_left" and c["frames"][0] <= 45 <= c["frames"][2])
    assert not bl2["accepted"] and bl2["reject_reason"] == "occluded"
    assert any(c["accepted"] for c in a["cycles"] if c["limb"] == "back_right")


def test_label_collapse_is_marker_switch():
    def collapse(r):
        if r["landmark"] == "back_right_paw" and 30 <= r["frame"] < 45:
            r["landmark"] = "_drop"
    rows = _rows_with(collapse)
    left = {r["frame"]: r for r in rows if r["landmark"] == "back_left_paw"}
    rows = [r for r in rows if r["landmark"] != "_drop"] + [
        {**left[f], "landmark": "back_right_paw"} for f in range(30, 45)]
    a, _ = pipeline.run(rows, synth.frames(), synth.VIDEO, Params())
    reasons = {c["reject_reason"] for c in a["cycles"] if c["limb"] in ("back_left", "back_right")}
    assert "marker_switch" in reasons


def test_paw_at_frame_edge_is_out_of_frame(synthetic_run):
    analysis, _ = synthetic_run
    assert {c["reject_reason"] for c in analysis["cycles"] if c["limb"] == "front_left"} == {"out_of_frame"}


def test_impossible_duration():
    a, _ = pipeline.run(synth.landmarks(), synth.frames(), synth.VIDEO, Params(max_cycle_s=0.5))
    assert {c["reject_reason"] for c in a["cycles"]} <= {"impossible_duration", "out_of_frame"}
    assert a["verdict"]["status"] == "needs_clearer_recording"


def test_outlier_cycle_rejected():
    from gait.quality import mark_outliers
    cycles = [{"cycle_s": d, "accepted": True, "reject_reason": None} for d in [1.0, 1.02, 0.98, 1.01, 0.99, 1.6]]
    mark_outliers(cycles, k=3.5)
    assert [c["reject_reason"] for c in cycles] == [None] * 5 + ["outlier"]


def test_front_view_gets_no_metrics():
    """Dog walking towards the camera: neck and tail overlap on screen."""
    def face_camera(r):
        if r["landmark"] in ("neck_base", "tail_base"):
            r["x_px"] = 480 + (5 if r["landmark"] == "tail_base" else -5)
    a, _ = pipeline.run(_rows_with(face_camera), synth.frames(), synth.VIDEO, Params())
    assert a["verdict"]["status"] == "needs_clearer_recording"
    assert "not_side_view" in a["verdict"]["reasons"]
    assert a["cycles"] == [] and a["totals"]["accepted"] == 0


def test_joint_rom_only_when_landmarks_reliable(synthetic_run):
    analysis, _ = synthetic_run
    accepted = [c for c in analysis["cycles"] if c["accepted"]]
    assert accepted
    for c in accepted:
        assert c["joints"]["elbow_rom_deg" if c["limb"].startswith("front") else "stifle_rom_deg"] is None

    def blur_knee(r):
        if r["landmark"] == "back_right_knee" and r["frame"] == 60:
            r["likelihood"] = 0.2
    a, _ = pipeline.run(_rows_with(blur_knee), synth.frames(), synth.VIDEO, Params())
    br2 = next(c for c in a["cycles"] if c["limb"] == "back_right" and c["frames"][0] <= 60 <= c["frames"][2])
    assert br2["accepted"] and br2["joints"]["tarsal_rom_deg"] is None
    assert "back_right_knee" in br2["joints"]["tarsal_unavailable_reason"]


def test_same_input_same_metrics(synthetic_run):
    a1, _ = synthetic_run
    a2, _ = pipeline.run(synth.landmarks(), synth.frames(), synth.VIDEO, Params())
    strip = lambda a: {k: v for k, v in a.items() if k != "timings_s"}  # noqa: E731
    assert strip(a1) == strip(a2)
