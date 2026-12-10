"""Gait metrics (paper's definitions): stance, swing, cycle, duty factor, 2D joint angle and range of motion."""
import numpy as np


def cycle_metrics(strike: int, off: int, next_strike: int, fps: float) -> dict:
    stance = (off - strike) / fps
    swing = (next_strike - off) / fps
    cycle = (next_strike - strike) / fps
    return {
        "strike_s": round(strike / fps, 3), "off_s": round(off / fps, 3), "next_strike_s": round(next_strike / fps, 3),
        "stance_s": round(stance, 3), "swing_s": round(swing, 3), "cycle_s": round(cycle, 3),
        "duty_factor": round(duty_factor(stance, cycle), 3),
    }


def duty_factor(stance_s: float, cycle_s: float) -> float:
    if cycle_s <= 0:
        raise ValueError("cycle duration must be positive")
    return stance_s / cycle_s


def joint_angle(proximal: np.ndarray, joint: np.ndarray, distal: np.ndarray) -> np.ndarray:
    """Projected 2D angle at `joint` in degrees (0-180), for arrays of shape (..., 2).
    Similarity transforms (pan, rotation, zoom) do not change it, so camera motion needs no correction here."""
    a = np.asarray(proximal, float) - joint
    b = np.asarray(distal, float) - joint
    cos = np.sum(a * b, axis=-1) / (np.linalg.norm(a, axis=-1) * np.linalg.norm(b, axis=-1))
    return np.degrees(np.arccos(np.clip(cos, -1.0, 1.0)))


def range_of_motion(angles: np.ndarray) -> float:
    return float(np.max(angles) - np.min(angles))
