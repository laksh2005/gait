"""Camera-motion check on real clips: a paw planted on the ground should be almost still after compensation.

  python scripts/camera_check.py clip_A clip_B > validation/camera_check.md

For every accepted cycle, the paw's net movement over the stance phase (strike to off) is measured on the screen and
in the ground frame (screen position moved back by the estimated camera motion). Needs data/clips and data/landmarks.
"""
import statistics
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from gait import camera, pipeline  # noqa: E402
from gait.landmarks import paw  # noqa: E402
from gait.params import Params  # noqa: E402
from gait.pose import CsvPoseAdapter  # noqa: E402
from app.preflight import probe  # noqa: E402


def check(clip: str) -> list[dict]:
    video = ROOT / "data" / "clips" / f"{clip}.mp4"
    lm = ROOT / "data" / "landmarks" / f"{clip}.csv"
    m = probe(video)
    info = {"fps": m["fps"], "width": m["width"], "height": m["height"], "n_frames": m["n_frames"]}
    kept = {}
    real = camera.estimate
    camera.estimate = lambda *a, **k: kept.setdefault("cam", real(*a, **k))
    try:
        analysis, tracks = pipeline.run(CsvPoseAdapter(lm.read_text(encoding="utf-8")).detect(),
                                        camera.read_frames(str(video)), info, Params())
    finally:
        camera.estimate = real
    rows = []
    for c in analysis["cycles"]:
        if not c["accepted"]:
            continue
        s, o, _ = c["frames"]
        p = tracks["clean"][paw(c["limb"])]
        xy = np.array([[np.nan if v is None else v for v in (x, y)] for x, y in zip(p["x"], p["y"])])
        ground = camera.to_reference(kept["cam"]["to_ref"], xy)
        if not np.isfinite(xy[s:o + 1]).all():
            continue
        rows.append({"clip": clip, "cycle": c["cycle_id"], "frames": o - s + 1,
                     "screen_px": float(np.linalg.norm(xy[o] - xy[s])),
                     "ground_px": float(np.linalg.norm(ground[o] - ground[s])),
                     "bl": analysis["params"]["body_length_px"],
                     "pan": analysis["camera_motion"]["median_abs_dx_px_per_frame"]})
    return rows


def main(clips: list[str]) -> None:
    print("| clip | accepted cycles checked | camera pan (px/frame) | planted paw, screen (px, median) | planted paw, ground (px, median) | ground as share of body length |")
    print("|---|---|---|---|---|---|")
    for clip in clips:
        r = check(clip)
        if not r:
            print(f"| {clip} | 0 | | | | |")
            continue
        sc, gr = statistics.median(x["screen_px"] for x in r), statistics.median(x["ground_px"] for x in r)
        print(f"| {clip} | {len(r)} | {r[0]['pan']} | {sc:.0f} | {gr:.0f} | {100 * gr / r[0]['bl']:.0f}% |")
    print()
    print("Per cycle (screen px -> ground px over the stance phase):")
    for clip in clips:
        print(f"- {clip}: " + ", ".join(f"{x['cycle']} {x['screen_px']:.0f}->{x['ground_px']:.0f}" for x in check(clip)))


if __name__ == "__main__":
    main(sys.argv[1:])
