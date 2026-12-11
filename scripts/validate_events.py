"""Compare detected foot events with hand-marked ones.

  python scripts/validate_events.py validation/clip_A_hand_events.csv results/clip_A.json

Hand file columns: limb, event (strike|off), frame. Each hand event is matched to the nearest detected event
of the same limb and type within 5 frames (167 ms at 30 FPS); unmatched hand events are 'missed'.
"""
import csv
import json
import statistics
import sys
from collections import defaultdict

MAX_FRAMES = 5
CODES = {"FL": "front_left", "FR": "front_right", "BL": "back_left", "BR": "back_right"}


def detected_events(result: dict) -> dict:
    """(limb, event) -> {frame: accepted?} from the cycles, strike / off / next strike."""
    fps = result["video"]["fps"]
    out = defaultdict(dict)
    for c in result["cycles"]:
        for key, ev in (("strike_s", "strike"), ("off_s", "off"), ("next_strike_s", "strike")):
            f = round(c[key] * fps)
            out[(c["limb"], ev)][f] = out[(c["limb"], ev)].get(f, False) or c["accepted"]
    return out


def main(hand_path: str, result_path: str) -> None:
    result = json.load(open(result_path, encoding="utf-8"))
    fps = result["video"]["fps"]
    det = detected_events(result)
    rows = list(csv.DictReader(open(hand_path, encoding="utf-8")))
    per = defaultdict(lambda: {"errors": [], "errors_accepted": [], "missed": 0, "hand": 0})
    for r in rows:
        key = (CODES.get(r["limb"], r["limb"]), r["event"])
        s = per[key]
        s["hand"] += 1
        cands = det.get(key, {})
        if not cands:
            s["missed"] += 1
            continue
        f = min(cands, key=lambda d: abs(d - int(r["frame"])))
        err = f - int(r["frame"])
        if abs(err) > MAX_FRAMES:
            s["missed"] += 1
            continue
        s["errors"].append(err)
        if cands[f]:
            s["errors_accepted"].append(err)

    print(f"| limb | event | hand-marked | matched (≤{MAX_FRAMES} fr) | mean error ms | mean abs error ms | max abs ms | matched in accepted cycles |")
    print("|---|---|---|---|---|---|---|---|")
    for (limb, ev), s in sorted(per.items()):
        e = [x * 1000 / fps for x in s["errors"]]  # frames -> ms
        if e:
            stats = f"{statistics.fmean(e):+.0f} | {statistics.fmean(map(abs, e)):.0f} | {max(map(abs, e)):.0f}"
        else:
            stats = "— | — | —"
        print(f"| {limb} | {ev} | {s['hand']} | {len(e)} | {stats} | {len(s['errors_accepted'])} |")
    t = result["totals"]
    print(f"\ncycles found {t['cycles_found']}, accepted {t['accepted']}, rejected {t['rejected']} {t['rejected_by_reason']}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
