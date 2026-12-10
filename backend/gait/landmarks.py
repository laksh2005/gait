"""How SuperAnimal-Quadruped keypoints relate to the paper's landmarks, and which joints we can measure.

Status is mapped (same anatomical point), approximate (close, with a note) or missing (model has no such point).
Checked by eye on clip A frames (see validation/landmarks.md).
"""

LIMBS = ["front_left", "front_right", "back_left", "back_right"]
LIMB_CODE = {"front_left": "FL", "front_right": "FR", "back_left": "BL", "back_right": "BR"}

LANDMARK_MAP = [
    {"paper": "eye", "source": "left_eye / right_eye", "status": "mapped", "note": None},
    {"paper": "nose", "source": "nose", "status": "mapped", "note": None},
    {"paper": "neck base", "source": "neck_base", "status": "mapped", "note": None},
    {"paper": "tail base", "source": "tail_base", "status": "mapped", "note": None},
    {"paper": "phalanges", "source": "<limb>_paw", "status": "approximate",
     "note": "paw centre, not a phalanx; used for foot events"},
    {"paper": "carpal", "source": "front_<side>_knee", "status": "approximate",
     "note": "SuperAnimal 'front knee' sits on the carpus (wrist), as in horse terminology"},
    {"paper": "tarsal", "source": "back_<side>_knee", "status": "approximate",
     "note": "SuperAnimal 'back knee' sits near the hock (tarsus) in side view, not the stifle"},
    {"paper": "shoulder", "source": "front_<side>_thai", "status": "approximate",
     "note": "'thai' (thigh) point is on the upper forelimb, between shoulder and elbow"},
    {"paper": "hip", "source": "back_<side>_thai", "status": "approximate",
     "note": "'thai' point is on the upper hind limb, below the hip joint"},
    {"paper": "elbow", "source": None, "status": "missing", "note": "no elbow keypoint"},
    {"paper": "stifle", "source": None, "status": "missing", "note": "no stifle keypoint"},
    {"paper": "metacarpal", "source": None, "status": "missing", "note": "no metacarpal keypoint"},
    {"paper": "metatarsal", "source": None, "status": "missing", "note": "no metatarsal keypoint"},
]

# Joint angle = angle at the middle landmark between the other two. Only joints whose three points exist.
# Paper joints without points (elbow, stifle, shoulder and hip angles) are reported as unavailable.
JOINTS = {
    "front": {"carpal": ("thai", "knee", "paw")},
    "back": {"tarsal": ("thai", "knee", "paw")},
}
UNAVAILABLE_JOINTS = {
    "front": {"elbow": "the pose model has no elbow landmark", "shoulder": "the pose model has no shoulder-joint landmark"},
    "back": {"stifle": "the pose model has no stifle landmark", "hip": "the pose model has no hip-joint landmark"},
}


def paw(limb: str) -> str:
    return f"{limb}_paw"


def limb_point(limb: str, part: str) -> str:
    return f"{limb}_{part}"
