"""Frame images for hand validation (written to data/validation/, never committed: they are frames of the video).

  python scripts/frames.py sheets clip_A          numbered contact sheets of every frame, for marking foot events
  python scripts/frames.py overlay clip_A 0 11 22  frames with the model's paw / knee / thai points drawn and labelled
"""
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "validation"
COLORS = {"front_left": (235, 99, 37), "front_right": (178, 145, 8), "back_left": (6, 119, 217), "back_right": (234, 51, 147)}


def frames(clip: str):
    cap = cv2.VideoCapture(str(ROOT / "data" / "clips" / f"{clip}.mp4"))
    while True:
        ok, f = cap.read()
        if not ok:
            return
        yield f


def sheets(clip: str, per_sheet: int = 16, cols: int = 4) -> None:
    """The paw band of each frame (55-82% of the height), frame number burned in."""
    OUT.mkdir(parents=True, exist_ok=True)
    tiles = []
    for i, f in enumerate(frames(clip)):
        h = f.shape[0]
        tile = cv2.resize(f[int(h * 0.55):int(h * 0.82)], None, fx=0.6, fy=0.6)
        cv2.putText(tile, str(i), (8, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 5)
        cv2.putText(tile, str(i), (8, 34), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2)
        tiles.append(tile)
    for s in range(0, len(tiles), per_sheet):
        chunk = tiles[s:s + per_sheet]
        chunk += [np.zeros_like(tiles[0])] * (-len(chunk) % cols)
        rows = [np.hstack(chunk[r:r + cols]) for r in range(0, len(chunk), cols)]
        path = OUT / f"{clip}_sheet_{s:03d}.jpg"
        cv2.imwrite(str(path), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
        print("wrote", path)


def overlay(clip: str, picks: list[int]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pts: dict[int, dict] = {}
    with (ROOT / "data" / "landmarks" / f"{clip}.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pts.setdefault(int(r["frame"]), {})[r["landmark"]] = (float(r["x_px"]), float(r["y_px"]), float(r["likelihood"]))
    for i, f in enumerate(frames(clip)):
        if i not in picks:
            continue
        for limb, color in COLORS.items():
            for part in ("thai", "knee", "paw"):
                p = pts.get(i, {}).get(f"{limb}_{part}")
                if not p:
                    continue
                x, y, lk = int(p[0]), int(p[1]), p[2]
                cv2.circle(f, (x, y), 9, color, -1 if lk >= 0.6 else 2)
                label = f"{limb[0].upper()}{limb.split('_')[1][0].upper()} {part} {lk:.2f}"
                cv2.putText(f, label, (x + 12, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        path = OUT / f"{clip}_overlay_{i:03d}.jpg"
        cv2.imwrite(str(path), f, [cv2.IMWRITE_JPEG_QUALITY, 85])
        print("wrote", path)


if __name__ == "__main__":
    mode, clip, *rest = sys.argv[1:]
    sheets(clip) if mode == "sheets" else overlay(clip, [int(x) for x in rest])
