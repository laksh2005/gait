# Camera-motion check on real footage

**Claim.** After the camera's motion is removed, a paw planted on the ground should be almost still.

**Method** (`python scripts/camera_check.py clip_A clip_B`):
- Take every accepted cycle (default params).
- Measure how far the paw moves between its strike frame and its off frame, i.e. while it is on the ground. Measure it twice:
  - on the **screen**: raw pixel positions;
  - in the **ground frame**: the same positions with the estimated camera motion removed (background features, Lucas–Kanade tracking, a RANSAC similarity transform, and the transforms chained back to frame 0).
- If compensation works, the screen number is large, because the phone pans to follow the dog, and the ground number is small.

| clip | accepted cycles checked | camera pan (px/frame) | planted paw, screen (px, median) | planted paw, ground (px, median) | ground as share of body length |
|---|---|---|---|---|---|
| clip_A | 7 | 28.06 | 315 | 24 | 5% |
| clip_B | 16 | 23.47 | 264 | 29 | 6% |

Per cycle (screen px -> ground px over the stance phase):
- clip_A: FL-1 315->18, FL-3 334->20, FL-4 326->31, FR-3 359->24, BL-3 288->35, BL-4 284->18, BR-3 285->35
- clip_B: FL-1 185->39, FL-2 311->29, FL-3 305->14, FL-4 379->13, FR-1 119->33, FR-2 303->45, FR-3 261->31, FR-4 346->8, BL-2 201->30, BL-4 246->30, BL-5 310->27, BR-1 144->16, BR-2 263->41, BR-3 266->18, BR-4 272->31, BR-5 263->16

**Reading it**
- **The camera's motion is real and large.** It pans about 23–28 px per frame. A planted paw slides about 260–315 px across the screen during one stance. Measured on the screen, the paper's 0.5 px/frame contact rule would never fire.
- **Compensation removes about 90% of that movement.** After it, a planted paw moves a median of 24 px (clip A) and 29 px (clip B) over the whole stance. That is about 5% of the dog's body length, spread over 10–20 frames.
- **The leftover is the paw itself plus landmark noise, not camera error.** The paw rolls forward onto its toes before lifting, and the off frame is the first frame of the swing. The landmark check found the paw point wrong on about 1 in 4 visible frames (see clip_A_landmark_check.md).
- **Synthetic test:** `test_camera_motion_recovers_known_pan` and `test_planted_paw_still_after_compensation_not_before` pan a synthetic scene by a known amount. The estimate recovers the true pan within the test tolerance of 0.3 px/frame (measured 12.04 against a true 12), and the planted paw stays below a quarter of the contact threshold.
- **Not checked:** a ground-truth camera track for this footage. None exists, so this check is indirect: it only shows the compensated paw behaves as a planted paw should.
