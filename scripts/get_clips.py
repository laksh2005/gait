"""Download the assessment video and cut the clips into data/clips/.

Usage: python scripts/get_clips.py
Needs yt-dlp (pip) and ffmpeg on PATH. The video and clips are never committed.
"""
import subprocess
import sys
from pathlib import Path

VIDEO_ID = "O6fw4vmJz7I"
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "video" / f"{VIDEO_ID}.mp4"
CLIPS_DIR = ROOT / "data" / "clips"

# clip_id: (from_s, to_s). A/B/C are from the brief; clip_front is a non-side-view part used to test refusal.
CLIPS = {
    "clip_A": (60.0, 63.7),
    "clip_B": (41.3, 46.7),
    "clip_C": (76.7, 79.7),
    "clip_front": (34.0, 38.0),  # wolfdog walking towards the camera
}


def main() -> None:
    SOURCE.parent.mkdir(parents=True, exist_ok=True)
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    if not SOURCE.exists():
        subprocess.run([sys.executable, "-m", "yt_dlp", "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
                        "--merge-output-format", "mp4", "-o", str(SOURCE),
                        f"https://www.youtube.com/watch?v={VIDEO_ID}"], check=True)
    for clip_id, (start, end) in CLIPS.items():
        out = CLIPS_DIR / f"{clip_id}.mp4"
        # Re-encode (not stream copy) so the clip starts exactly at `start`, not at the previous keyframe.
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start}", "-to", f"{end}",
                        "-i", str(SOURCE), "-an", "-c:v", "libx264", "-crf", "18", str(out)], check=True)
        print("wrote", out)


if __name__ == "__main__":
    main()
