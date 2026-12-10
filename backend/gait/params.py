"""Pipeline parameters.

Every threshold is stored in physical units (seconds, Hz, body-lengths per second) and converted
to frames or pixels per clip in `derive()`. That is what makes them scale with frame rate and with the
dog's size on screen. The paper's values were set for a fixed camera at 120 FPS; the notes on each
field say how the default here relates to the paper.
"""
from dataclasses import asdict, dataclass, fields, replace


@dataclass(frozen=True)
class Params:
    # Cleaning (paper: drop p <= 0.6, interpolate gaps up to 10 frames at 120 FPS = 0.083 s)
    min_likelihood: float = 0.6
    max_gap_s: float = 0.1  # 3 frames at 30 FPS (0.083 s rounds to 2; one extra frame tolerates 30 FPS blur)
    # Smoothing (paper: 10th-order median filter, i.e. 10 frames at 120 FPS, then 4th-order Butterworth at 18 Hz)
    median_window_s: float = 0.1  # rounded to an odd number of frames
    lowpass_hz: float = 6.0  # 18 Hz is above Nyquist (15 Hz) at 30 FPS; capped at 0.4 * fps in derive()
    # Foot contact (paper: paw speed < 0.5 px/frame, fixed camera, 120 FPS). Expressed relative to the dog's
    # body length (neck base to tail base) so it does not depend on zoom, distance or frame rate.
    contact_speed_bl_per_s: float = 0.6
    min_stance_s: float = 0.1
    min_swing_s: float = 0.1
    # Cycle review. Plausibility bounds for a walking dog, not clinical thresholds.
    min_cycle_s: float = 0.3
    max_cycle_s: float = 2.0
    max_interp_fraction: float = 0.2
    marker_jump_bl_per_frame: float = 0.35  # a paw cannot move this far between two frames
    paw_merge_bl: float = 0.06  # left and right paw labels this close = both labels on one paw
    outlier_mad_k: float = 3.5
    edge_margin_px: float = 8.0
    # Clip verdict
    side_view_min_fraction: float = 0.6
    side_view_min_ratio: float = 0.9  # horizontal body length / leg length; near 0 when facing the camera
    min_accepted_cycles: int = 2
    camera_min_inliers: int = 15


def derive(p: Params, fps: float) -> dict:
    """Frame-based values for this clip's frame rate."""
    median = max(1, round(p.median_window_s * fps))
    return {
        "max_gap_frames": max(0, round(p.max_gap_s * fps)),
        "median_window_frames": median if median % 2 else median + 1,
        "lowpass_hz_used": min(p.lowpass_hz, 0.4 * fps),
        "min_stance_frames": max(1, round(p.min_stance_s * fps)),
        "min_swing_frames": max(1, round(p.min_swing_s * fps)),
    }


def from_dict(values: dict | None, base: Params | None = None) -> Params:
    """Build Params from user input. Unknown names and non-positive values are rejected."""
    base = base or Params()
    known = {f.name: f.type for f in fields(Params)}
    changes = {}
    for name, value in (values or {}).items():
        if name not in known:
            raise ValueError(f"unknown parameter '{name}'")
        try:
            value = int(value) if known[name] in (int, "int") else float(value)
        except (TypeError, ValueError):
            raise ValueError(f"parameter '{name}' must be a number") from None
        if value < 0 or (value == 0 and name != "min_likelihood"):
            raise ValueError(f"parameter '{name}' must be positive")
        if name == "min_likelihood" and value >= 1:
            raise ValueError("min_likelihood must be below 1")
        changes[name] = value
    return replace(base, **changes)


def to_dict(p: Params) -> dict:
    return asdict(p)
