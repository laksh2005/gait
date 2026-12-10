"""Checks a video (and its landmark file) before any job is queued, and explains problems in plain words."""
import json
import math
import subprocess
from pathlib import Path

from gait.pose import CsvPoseAdapter

VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}
MIN_SECONDS, MAX_SECONDS = 1.0, 20.0
MIN_FPS = 24
MIN_SHORT_SIDE = 360


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                          "stream=width,height,r_frame_rate,nb_read_frames,codec_name:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True)
    info = json.loads(out.stdout or "{}")
    if not info.get("streams"):
        raise ValueError("This file doesn't contain a video we can read.")
    s = info["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"width": int(s["width"]), "height": int(s["height"]), "fps": round(num / den, 3) if den else 0.0,
            "duration_s": float(info.get("format", {}).get("duration", 0)), "n_frames": int(s.get("nb_read_frames", 0)),
            "codec": s.get("codec_name")}


def check_video(meta: dict, from_s: float | None, to_s: float | None) -> list[str]:
    """Problems with the (trimmed) video, in plain words. Empty list = fine."""
    problems = []
    start, end = from_s or 0.0, to_s if to_s is not None else meta["duration_s"]
    if from_s is not None or to_s is not None:
        if start < 0 or end > meta["duration_s"] + 0.05 or end <= start:
            return [f"The start and end times must be inside the video (0 to {meta['duration_s']:.1f} s), with the end after the start."]
    length = end - start
    if length < MIN_SECONDS:
        problems.append(f"The clip is {length:.1f} s long. We need at least {MIN_SECONDS:.0f} s of walking to find a full step.")
    if length > MAX_SECONDS:
        problems.append(f"The clip is {length:.0f} s long. Please choose a start and end time around one side-on pass "
                        f"of up to {MAX_SECONDS:.0f} s, so only side-view walking is analysed.")
    if meta["fps"] < MIN_FPS:
        problems.append(f"The video has {meta['fps']:.0f} frames per second. At least {MIN_FPS} is needed to time steps.")
    if min(meta["width"], meta["height"]) < MIN_SHORT_SIDE:
        problems.append(f"The video is {meta['width']}x{meta['height']} pixels. Paws are too small to track below "
                        f"{MIN_SHORT_SIDE} pixels on the short side.")
    return problems


def normalise(src: Path, dst: Path, from_s: float | None, to_s: float | None) -> None:
    """Trim (frame-accurate) and re-encode to H.264 MP4 so every browser can play it in the report."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if from_s is not None:
        cmd += ["-ss", f"{from_s}"]
    if to_s is not None:
        cmd += ["-to", f"{to_s}"]
    cmd += ["-i", str(src), "-an", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)


def load_landmarks(csv_text: str, meta_text: str | None, n_frames: int, fps: float, from_s: float | None,
                   source_frames: int) -> tuple[list[dict], dict, list[str]]:
    """Parse the Colab landmark file and line it up with the clip. Accepts a file made for the clip itself,
    or for the whole video when a start time was given (rows are then shifted to the clip)."""
    try:
        adapter = CsvPoseAdapter(csv_text, meta_text)
        rows = adapter.detect()
    except (KeyError, ValueError) as e:
        return [], {}, [f"The landmark file could not be read ({e}). Use the CSV written by the Colab notebook."]
    frames = max(r["frame"] for r in rows) + 1
    if frames == source_frames and from_s:  # landmarks for the full upload: cut out the clip
        f0 = math.ceil(from_s * fps - 1e-6)
        rows = [{**r, "frame": r["frame"] - f0, "time_s": round((r["frame"] - f0) / fps, 6)}
                for r in rows if f0 <= r["frame"] < f0 + n_frames]
        frames = n_frames
    if abs(frames - n_frames) > 1:
        return [], {}, [f"The landmark file covers {frames} frames but the clip has {n_frames}. "
                        f"Run the Colab notebook on this exact clip."]
    names = {r["landmark"] for r in rows}
    needed = {"neck_base", "tail_base", "front_left_paw", "front_right_paw", "back_left_paw", "back_right_paw"}
    if not needed <= names:
        return [], {}, [f"The landmark file is missing {', '.join(sorted(needed - names))}. "
                        f"It must come from SuperAnimal-Quadruped (or an adapter with the same landmark names)."]
    return rows, adapter.model_info, []
