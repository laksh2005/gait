"""Foot events from paw speed relative to the ground (paper: speed below a threshold = paw on the ground)."""
import numpy as np


def contact(speed_bl_per_s: np.ndarray, threshold: float, min_stance_frames: int, min_swing_frames: int) -> np.ndarray:
    """Boolean contact per frame. Contact runs shorter than min_stance are dropped and swing runs shorter
    than min_swing are filled, so a single noisy frame cannot create a step."""
    c = speed_bl_per_s < threshold
    c = _remove_short_runs(c, True, min_stance_frames)
    return _remove_short_runs(c, False, min_swing_frames)


def _remove_short_runs(c: np.ndarray, value: bool, min_len: int) -> np.ndarray:
    c = c.copy()
    for start, end in runs(c):
        # runs touching the clip edges are left alone: they may continue outside the clip
        if c[start] == value and end - start < min_len and start > 0 and end < len(c):
            c[start:end] = not value
    return c


def runs(c: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) of runs of equal values, end exclusive."""
    edges = np.flatnonzero(np.diff(c.astype(int))) + 1
    bounds = np.concatenate([[0], edges, [len(c)]])
    return [(int(a), int(b)) for a, b in zip(bounds[:-1], bounds[1:])]


def events(c: np.ndarray) -> tuple[list[int], list[int]]:
    """Foot-strike frames (swing -> contact) and foot-off frames (contact -> swing).
    A strike is the first frame on the ground; a foot-off is the first frame in the air."""
    d = np.diff(c.astype(int))
    return (np.flatnonzero(d == 1) + 1).tolist(), (np.flatnonzero(d == -1) + 1).tolist()


def cycles(strikes: list[int], offs: list[int]) -> list[tuple[int, int, int]]:
    """(strike, off, next_strike) for each pair of consecutive strikes with one foot-off between them."""
    out = []
    for s, nxt in zip(strikes[:-1], strikes[1:]):
        between = [o for o in offs if s < o < nxt]
        if len(between) == 1:
            out.append((s, between[0], nxt))
    return out
