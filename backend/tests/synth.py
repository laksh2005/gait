"""A synthetic dog walking past a panning camera, with known ground truth.

Each paw is planted (still on the ground) for STANCE frames, then swings forward for SWING frames.
The camera pans to follow the dog, so a planted paw moves on screen at the pan speed: exactly the
problem in the real footage.
"""
import cv2
import numpy as np

FPS, N, W, H = 30, 120, 960, 960
PAN = 12  # px/frame the camera moves (and the dog walks)
CYCLE, STANCE = 30, 18  # frames: 1.0 s cycle, duty factor 0.6
PHASE = {"front_left": 0, "front_right": 15, "back_left": 8, "back_right": 23}
BODY_LEN = 200


def _paw_x(t: np.ndarray, phase: int, start_x: float) -> np.ndarray:
    """World x of a paw: still during stance, cosine-eased forward during swing."""
    stride = PAN * CYCLE
    x = np.empty(len(t))
    for i, ti in enumerate(t):
        k, u = divmod(ti + (CYCLE - phase) % CYCLE, CYCLE)
        base = start_x + k * stride
        x[i] = base if u < STANCE else base + stride * (1 - np.cos(np.pi * (u - STANCE) / (CYCLE - STANCE))) / 2
    return x


def landmarks(pan: int = PAN, likelihood: float = 0.95) -> list[dict]:
    t = np.arange(N)
    cam_x = pan * t  # camera offset: image x = world x - cam_x
    centre = 480 + PAN * t  # dog centre in world coords
    rows = []

    def add(name, x, y):
        for f in range(N):
            rows.append({"frame": f, "time_s": f / FPS, "landmark": name, "x_px": float(x[f] - cam_x[f]),
                         "y_px": float(y[f]), "likelihood": likelihood})

    add("neck_base", centre - BODY_LEN / 2, np.full(N, 500.0))
    add("tail_base", centre + BODY_LEN / 2, np.full(N, 500.0))
    for limb, ph in PHASE.items():
        offset = -80 if limb.startswith("front") else 80
        px = _paw_x(t, ph, 480 + offset - PAN * CYCLE / 2)
        add(f"{limb}_paw", px, np.full(N, 700.0))
        add(f"{limb}_knee", px - 5, np.full(N, 630.0))
        add(f"{limb}_thai", (px + centre + offset) / 2, np.full(N, 560.0))
    return rows


def frames(pan: int = PAN):
    """Frames cut from one large textured ground image, shifted by the camera pan."""
    rng = np.random.default_rng(0)
    tex = cv2.GaussianBlur((rng.random((H, W + pan * N + 10)) * 255).astype(np.uint8), (0, 0), 2)
    for t in range(N):
        yield tex[:, pan * t: pan * t + W]


def expected_strikes(limb: str) -> list[int]:
    """Frames where the paw's stance starts (first frame on the ground)."""
    return [f for f in range(1, N) if (f + (CYCLE - PHASE[limb]) % CYCLE) % CYCLE == 0]


VIDEO = {"fps": FPS, "width": W, "height": H, "n_frames": N}
