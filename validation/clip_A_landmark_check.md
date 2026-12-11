# Clip A: 10-frame landmark check

**Method.** Ten frames (0, 11, 22, 33, 44, 55, 66, 77, 88, 99) were drawn with the model's thai / knee / paw points for all four limbs (`python scripts/frames.py overlay clip_A …`).
- **Who checked:** the user looked at each picture and listed the points that were wrong or not visible. Claude typed the list into [clip_A_landmark_check.csv](clip_A_landmark_check.csv). Claude did not look at these ten pictures before the user finished.
- **Marks:** `y` = on the right body part of the right limb, `n` = wrong, `hidden` = the limb is outside the frame.
- **Left and right:** the dog walks to the left, so the left limbs (FL, BL) are the ones nearer the camera.

**Result.** 120 points: 95 correct, 19 wrong, 6 hidden. Of the 114 visible points, **17% are wrong**.

| | wrong / visible |
|---|---|
| thai | 2 / 40 |
| knee | 8 / 37 |
| paw | 9 / 37 |
| near limbs (FL, BL) | 6 / 58 |
| far limbs (FR, BR) | 13 / 56 |

**Reading it**
- **The paws and knees are the weak points.** About one in four is wrong, against 1 in 20 for the thai points. The paws are the points every foot event and every cycle time comes from.
- **The far limbs are wrong about twice as often as the near ones** (23% against 10%).
- **The errors are clustered, not spread out.** They fall in 6 of the 10 frames: 0, 11, 22, 55, 66 and 77. Frames 33, 44, 88 and 99 had no wrong point, and 88 and 99 were fully correct. The user's note on one frame, "65", was taken to mean 55 because the picture files are numbered 55 and 66.
- **Not tested:** why the errors cluster. The likely cause is that the limbs cross or overlap in those frames, but this was not checked.

**What this means for the pipeline**
- Foot events and cycles built on a wrong paw point would be wrong, which fits the cycles the pipeline rejects on clip A (`marker_switch`, 3 of 15).
- The quality gate is therefore needed: it rejects a cycle when a point jumps or two paws merge, instead of reporting it.
- The accepted cycles are not checked point by point. The clip A timing comparison in [clip_A_events.md](clip_A_events.md) is the test of whether those hold up.
- The landmark map was not changed.
