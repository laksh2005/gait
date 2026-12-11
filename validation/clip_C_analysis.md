# Clip C: why it gets no metrics

**Result:** `needs_clearer_recording`. Reasons: `dog_not_tracked`, `too_few_reliable_cycles`. No cycles were found.

## What is in the clip
The dog walks towards the left side of the frame, but the camera frames the handler. Because of that, the dog's back half (hips, back legs and tail) is outside the right edge of the frame in every one of the 90 frames.

## What the pose model reports
Median likelihood over 90 frames, and the number of frames at 0.6 or above:

| landmark | median likelihood | frames ≥ 0.6 |
|---|---|---|
| neck_base | 0.80 | 90 / 90 |
| front_left_paw | 0.84 | 89 / 90 |
| back_middle | 0.60 | 44 / 90 |
| tail_base | 0.17 | 21 / 90 |
| back_left_paw | 0.10 | 3 / 90 |

## How the pipeline responds
- **Body length.** The neck_base → tail_base distance sets every speed and distance threshold, so it has to be known. Without the tail base it is not: the longest run in which the body points are all OK is shorter than two minimum cycles (0.6 s), so the clip gets `dog_not_tracked`.
- **No metrics.** Without a usable window there are no cycles, and the clip is not reported with zero cycles, which would read as a measurement. It gets no metrics and a reason the owner can act on: "film the whole dog".
- **Front legs.** The front legs alone are tracked well, but the pipeline does not report them on their own. The paper's measures are per limb within a whole-body gait, and the contact threshold has no body-length scale without the tail base.

Reproduce: `python backend/cli.py clip_C`.
