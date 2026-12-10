// Plain-language text for machine-readable reasons (same wording as backend/ai/facts.py).
export const REASON = {
  occluded: "paw hidden for part of the step",
  out_of_frame: "paw outside the picture",
  low_confidence: "tracker not confident about the paw",
  marker_switch: "left and right paws mixed up",
  excess_interpolation: "too much of the step filled in",
  impossible_duration: "step timing not physically plausible",
  outlier: "very different from the other steps",
  camera_motion_unreliable: "camera moved too much to measure against the ground",
  not_side_view: "dog not filmed from the side",
  excluded_by_reviewer: "excluded by a reviewer",
  dog_not_tracked: "dog not tracked for long enough",
  too_few_reliable_cycles: "too few steps could be measured reliably",
};
export const reason = (r) => REASON[r] || r;

export const LIMBS = ["front_left", "front_right", "back_left", "back_right"];
export const LIMB_LABEL = { front_left: "front left", front_right: "front right", back_left: "back left", back_right: "back right" };
export const LIMB_COLOR = { front_left: "var(--fl)", front_right: "var(--fr)", back_left: "var(--bl)", back_right: "var(--br)" };

export const fmt = (v, d = 2) => (v === null || v === undefined ? "—" : Number(v).toFixed(d));
export const isAccepted = (c) => (c.review?.decision ? c.review.decision === "accept" : c.accepted);
