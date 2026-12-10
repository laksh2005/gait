"""Cleaning and smoothing, paper-aligned (confidence cut-off, short-gap interpolation, longest segment,
median filter then low-pass Butterworth), with every window converted from seconds to this clip's frames."""
import numpy as np
from scipy.signal import butter, filtfilt, medfilt

OK, INTERP, LOW = 0, 1, 2  # per-frame quality flag of a landmark


def clean_track(xyp: np.ndarray, min_likelihood: float, max_gap_frames: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (xy, flags) for one landmark.

    Frames with likelihood >= min_likelihood are OK. Gaps of up to max_gap_frames between OK frames are
    linearly interpolated (INTERP). Everything else keeps the raw position but is flagged LOW, so later
    stages can reject any cycle that depends on it instead of silently using it.
    """
    xy = xyp[:, :2].copy()
    good = xyp[:, 2] >= min_likelihood
    flags = np.where(good, OK, LOW)
    idx = np.flatnonzero(good)
    for a, b in zip(idx[:-1], idx[1:]):
        gap = b - a - 1
        if 0 < gap <= max_gap_frames:
            t = np.arange(1, gap + 1) / (gap + 1)
            xy[a + 1:b] = xy[a] + t[:, None] * (xy[b] - xy[a])
            flags[a + 1:b] = INTERP
    return xy, flags


def longest_run(mask: np.ndarray) -> tuple[int, int]:
    """(start, end) of the longest run of True, end exclusive. (0, 0) when there is none."""
    best, start = (0, 0), None
    for i, v in enumerate(np.append(mask, False)):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start > best[1] - best[0]:
                best = (start, i)
            start = None
    return best


def smooth(series: np.ndarray, fps: float, median_frames: int, lowpass_hz: float) -> np.ndarray:
    """Median filter then zero-phase 4th-order Butterworth low-pass, along axis 0."""
    out = np.asarray(series, dtype=float).copy()
    cols = out.reshape(len(out), -1)
    b, a = butter(4, lowpass_hz / (fps / 2))
    for c in range(cols.shape[1]):
        col = medfilt(cols[:, c], median_frames) if median_frames > 1 and len(cols) >= median_frames else cols[:, c]
        # shortcut: series shorter than the filter's padding are only median-filtered; real clips are 60+ frames.
        cols[:, c] = filtfilt(b, a, col) if len(col) > 3 * max(len(a), len(b)) else col
    return cols.reshape(out.shape)
