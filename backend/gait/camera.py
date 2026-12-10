"""Camera motion from the background, so paw speed can be measured relative to the ground.

For each pair of frames we track corner features with Lucas-Kanade optical flow and fit a similarity
transform (translation, rotation, uniform scale) with RANSAC. Features on the dog are masked out using
its landmarks; the handler and burned-in captions (which stay still on screen while the camera pans) are
rejected as RANSAC outliers. Features are taken from the ground band around the paws first, because
a handheld camera also translates, and distant trees then move less on screen than the ground the paws stand on.
"""
from collections.abc import Iterable

import cv2
import numpy as np

DOWNSCALE = 0.5  # track on half-resolution frames; transforms are scaled back to full-resolution pixels
MIN_GROUND_FEATURES = 40


def read_frames(video_path: str) -> Iterable[np.ndarray]:
    cap = cv2.VideoCapture(video_path)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                return
            yield frame
    finally:
        cap.release()


def _mask(shape, box, ground_only: bool) -> np.ndarray:
    h, w = shape
    mask = np.full((h, w), 255, np.uint8)
    if box is not None:
        x0, y0, x1, y1 = (np.array(box) * DOWNSCALE).astype(int)
        if ground_only:
            mask[: max(0, (y0 + y1) // 2)] = 0  # keep the band from mid-dog downwards: the ground plane
        mask[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 0
    return mask


def _track(prev, cur, mask):
    p0 = cv2.goodFeaturesToTrack(prev, maxCorners=500, qualityLevel=0.01, minDistance=7, mask=mask)
    if p0 is None or len(p0) < 3:
        return None, None
    p1, st, _ = cv2.calcOpticalFlowPyrLK(prev, cur, p0, None, winSize=(21, 21), maxLevel=3)
    back, st2, _ = cv2.calcOpticalFlowPyrLK(cur, prev, p1, None, winSize=(21, 21), maxLevel=3)
    good = (st[:, 0] == 1) & (st2[:, 0] == 1) & (np.linalg.norm((back - p0)[:, 0], axis=1) < 1.0)
    return p0[good], p1[good]


def estimate(frames: Iterable[np.ndarray], boxes: list, min_inliers: int) -> dict:
    """Per-frame camera motion.

    boxes[t] is the dog's bounding box (x0, y0, x1, y1) in frame t, or None.
    Returns A (T,2,3): maps frame t pixels to frame t+1 pixels (last one is identity);
    to_ref (T,2,3): maps frame t pixels into frame 0 ("ground") pixels; inliers (T,); ok (T,) bool.
    """
    cv2.setRNGSeed(0)  # RANSAC sampling is random; seed it so the same video gives the same numbers
    A, inliers, region = [], [], []
    prev = None
    for t, frame in enumerate(frames):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        gray = cv2.resize(gray, None, fx=DOWNSCALE, fy=DOWNSCALE, interpolation=cv2.INTER_AREA)
        if prev is not None:
            box = boxes[t - 1] if t - 1 < len(boxes) else None
            p0, p1 = _track(prev, gray, _mask(prev.shape, box, ground_only=True))
            used = "ground"
            if p0 is None or len(p0) < MIN_GROUND_FEATURES:
                p0, p1 = _track(prev, gray, _mask(prev.shape, box, ground_only=False))
                used = "full_frame"
            m, n_in = np.array([[1.0, 0, 0], [0, 1.0, 0]]), 0
            if p0 is not None and len(p0) >= 3:
                cv2.setRNGSeed(t)
                est, inl = cv2.estimateAffinePartial2D(p0, p1, method=cv2.RANSAC, ransacReprojThreshold=1.5)
                if est is not None:
                    m, n_in = est, int(inl.sum())
                    m[:, 2] /= DOWNSCALE  # translation back to full-resolution pixels
            A.append(m)
            inliers.append(n_in)
            region.append(used)
        prev = gray
    A.append(np.array([[1.0, 0, 0], [0, 1.0, 0]]))
    inliers.append(inliers[-1] if inliers else 0)
    region.append(region[-1] if region else "none")
    A = np.array(A)
    inliers = np.array(inliers)
    return {"A": A, "to_ref": chain_to_reference(A), "inliers": inliers,
            "ok": inliers >= min_inliers, "region": region}


def chain_to_reference(A: np.ndarray) -> np.ndarray:
    """to_ref[t] maps frame-t pixels to frame-0 pixels: to_ref[t+1] = to_ref[t] @ inverse(A[t])."""
    out = np.zeros_like(A)
    cur = np.eye(3)
    for t in range(len(A)):
        out[t] = cur[:2]
        step = np.vstack([A[t], [0, 0, 1]])
        cur = cur @ np.linalg.inv(step)
    return out


def to_reference(to_ref: np.ndarray, xy: np.ndarray) -> np.ndarray:
    """Apply per-frame transforms to points xy (T,2)."""
    return np.einsum("tij,tj->ti", to_ref[:, :, :2], xy) + to_ref[:, :, 2]


def summary(cam: dict) -> dict:
    A = cam["A"][:-1]
    scale = np.sqrt(np.abs(np.linalg.det(A[:, :, :2]))) if len(A) else np.ones(1)
    return {
        "method": "background feature tracking (Lucas-Kanade + RANSAC similarity transform), dog masked, ground band first",
        "median_abs_dx_px_per_frame": round(float(np.median(np.abs(A[:, 0, 2]))) if len(A) else 0.0, 2),
        "median_abs_dy_px_per_frame": round(float(np.median(np.abs(A[:, 1, 2]))) if len(A) else 0.0, 2),
        "median_scale_change_per_frame": round(float(np.median(np.abs(scale - 1))), 4),
        "median_inliers": int(np.median(cam["inliers"])),
        "frames_unreliable": int((~cam["ok"]).sum()),
        "frames_full_frame_fallback": sum(r == "full_frame" for r in cam["region"]),
    }
