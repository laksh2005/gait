"""Write results/<clip>.json (brief section 7.1) and results/<clip>_cycles.csv for clips in data/clips/.

Usage: python backend/cli.py clip_A clip_B clip_C [--param lowpass_hz=8 ...]
Needs data/clips/<clip>.mp4 (scripts/get_clips.py) and data/landmarks/<clip>.csv (colab notebook).
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from app.preflight import probe  # noqa: E402
from gait import camera, pipeline  # noqa: E402
from gait.params import from_dict  # noqa: E402
from gait.pose import CsvPoseAdapter  # noqa: E402
from get_clips import CLIPS, VIDEO_ID  # noqa: E402

CSV_FIELDS = ["cycle_id", "limb", "strike_s", "off_s", "next_strike_s", "stance_s", "swing_s", "cycle_s",
              "duty_factor", "stride_length_bl", "accepted", "reject_reason", "joints"]


def run_clip(clip: str, params: dict) -> dict:
    video = ROOT / "data" / "clips" / f"{clip}.mp4"
    lm = ROOT / "data" / "landmarks" / f"{clip}.csv"
    meta_file = lm.with_name(f"{clip}_pose_meta.json")
    adapter = CsvPoseAdapter(lm.read_text(encoding="utf-8"),
                             meta_file.read_text(encoding="utf-8") if meta_file.exists() else None)
    m = probe(video)
    info = {"fps": m["fps"], "width": m["width"], "height": m["height"], "n_frames": m["n_frames"]}
    analysis, _ = pipeline.run(adapter.detect(), camera.read_frames(str(video)), info, from_dict(params))
    start, end = CLIPS.get(clip, (None, None))
    source = {"video": VIDEO_ID, "from_s": start, "to_s": end, **adapter.model_info}
    return pipeline.contract(analysis, f"cli_{clip}", 1, clip, source)


def write(result: dict, out_dir: Path) -> None:
    out_dir.mkdir(exist_ok=True)
    clip = result["clip_id"]
    (out_dir / f"{clip}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with (out_dir / f"{clip}_cycles.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, CSV_FIELDS)
        w.writeheader()
        for c in result["cycles"]:
            w.writerow({k: json.dumps(c[k]) if k == "joints" else c[k] for k in CSV_FIELDS})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clips", nargs="+")
    ap.add_argument("--param", action="append", default=[], help="name=value, e.g. lowpass_hz=8")
    ap.add_argument("--out", default=str(ROOT / "results"))
    args = ap.parse_args()
    params = dict(p.split("=", 1) for p in args.param)
    for clip in args.clips:
        r = run_clip(clip, params)
        write(r, Path(args.out))
        t = r["totals"]
        print(f"{clip}: {r['verdict']['status']} {r['verdict']['reasons']} | found {t['cycles_found']}, "
              f"accepted {t['accepted']}, rejected {t['rejected']} {t['rejected_by_reason']}")


if __name__ == "__main__":
    main()
