"""Round 2: comparing the dog with itself (left vs right, stride vs stride, limb phase)."""
import pytest

import synth
from gait import pipeline
from gait.compare import compare
from gait.params import Params


def cyc(limb, strike, stance=0.4, cycle=0.8, length=1.0):
    return {"limb": limb, "strike_s": strike, "next_strike_s": round(strike + cycle, 3), "cycle_s": cycle,
            "stance_s": stance, "swing_s": round(cycle - stance, 3), "duty_factor": stance / cycle,
            "stride_length_bl": length}


def walk(right_stance=0.4, n=4, hind_offset=0.4):
    out = []
    for i in range(n):
        t = i * 0.8
        out += [cyc("front_left", t), cyc("front_right", t + 0.4, stance=right_stance),
                cyc("back_left", t + 0.2), cyc("back_right", t + 0.2 + hind_offset)]
    return out


def row(r, pair, metric):
    return next(x for x in r["left_right"] if x["pair"] == pair and x["metric"] == metric)


def test_symmetric_walk_is_not_flagged():
    r = compare(walk(), fps=30)
    assert all(not x["flag"] for x in r["left_right"])
    assert r["cadence_strides_per_min"]["value"] == pytest.approx(75)
    assert r["speed_bl_per_s"]["value"] == pytest.approx(1.25)
    assert r["limb_phase"]["hind"]["value"] == pytest.approx(0.5)


def test_difference_flagged_only_when_bigger_than_margin():
    small = row(compare(walk(right_stance=0.43), fps=30), "front", "stance_s")  # 1 frame: inside the 2-frame floor
    big = row(compare(walk(right_stance=0.55), fps=30), "front", "stance_s")
    assert small["margin"] > abs(small["difference"]) and not small["flag"]
    assert big["difference"] == pytest.approx(-0.15) and big["flag"]


def test_too_few_strides_gives_null_with_reason():
    r = compare(walk(n=2), fps=30)
    x = row(r, "hind", "duty_factor")
    assert x["left"] is None and x["difference"] is None and not x["flag"] and "need 3" in x["reason"]
    assert r["per_limb"]["back_left"]["stride_cv"]["value"] is None


def test_hind_paws_landing_together_gives_phase_near_zero():
    r = compare(walk(hind_offset=0.01), fps=30)  # bunny-hop-like: both hind paws land within a frame
    assert min(r["limb_phase"]["hind"]["value"], 1 - r["limb_phase"]["hind"]["value"]) < 0.05


def test_stride_lengths_on_synthetic_clip():
    analysis, _ = pipeline.run(synth.landmarks(), synth.frames(), synth.VIDEO, Params())
    lengths = [c["stride_length_bl"] for c in analysis["cycles"] if c["accepted"]]
    assert lengths and all(0.2 < x < 3 for x in lengths)
    assert "left_right" in analysis["comparison"]
