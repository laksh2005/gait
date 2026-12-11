# Engineering note

## 1. Reading the paper, and where it does not carry over
Gill et al. (2025) is a method blueprint, not a validated clinical tool. The method: a custom DeepLabCut model, a fixed camera at 120 fps, low-confidence points dropped, short gaps filled, a median filter then a Butterworth filter, ground contact defined as paw speed below 0.5 px/frame, cycles screened by hand, and stance, swing, cycle duration, duty factor and 2D range of motion (ROM) per cycle. Five weak points shaped this build:

- **The contact threshold has no unit that travels.** 0.5 px/frame depends on that camera's distance, its zoom and its frame rate. Here it is stated in **body lengths per second** (default 0.6) and converted for each clip using the median neck-to-tail length in the ground frame and the clip's fps. The pixel value that results is written into `params` (`contact_speed_px_per_frame`, 9.6 for clip A), so it is visible, not hidden.
- **The filter constants are tied to 120 fps.** An 18 Hz low-pass is above the Nyquist limit at 30 fps (15 Hz). The cutoff is therefore `min(lowpass_hz, 0.4·fps)`, default 6 Hz. Gap length and median window are given in seconds (0.1 s): the paper's 10 frames is 83 ms at 120 fps, which is 3 frames here.
- **Screening was done by hand, and the reference was the literature.** The comparison was against published values, not a gold standard. So "the model predicted it" is never treated as "measured". Every cycle passes a coded quality gate, and every rejection carries a machine-readable reason.
- **The camera was fixed.** This footage is handheld and pans to follow the dog (section 3).
- **The brief has the same kind of problem.** Its example `params` use `contact_speed_px_per_frame: 2.0` and `max_gap_frames: 3`, which is the same frame-locked pattern. They are kept as derived output fields, never as inputs.

## 2. Pose model, licence, landmark map
- **Model:** DeepLabCut **SuperAnimal-Quadruped** (`hrnet_w32` with the `fasterrcnn_resnet50_fpn_v2` detector, DLC 3.0.3). It runs in **Colab on a T4 GPU** (`colab/pose_superanimal.ipynb`) without video adaptation, and writes the brief's row format `{frame, time_s, landmark, x_px, y_px, likelihood}`.
- **Licence:** the weights are for academic, non-commercial use only. That is acceptable for this assessment and is shown in every result's `source`.
- **Adapter:** the backend sees only `PoseAdapter.detect()` in `gait/pose.py`, so another model only has to produce the same rows. No network was trained.
- **Landmark map:** in `gait/landmarks.py` and shown in the report's technical view.
  - Mapped: eye, nose, neck base, tail base.
  - Approximate:
    - phalanges ≈ paw centre;
    - carpal ≈ "front knee";
    - tarsal ≈ "back knee";
    - shoulder and hip ≈ the upper-limb "thai" point.
  - Missing: elbow, stifle, metacarpal, metatarsal.
- **Consequence for joint angles:** only carpal and tarsal ROM can be computed (thai–knee–paw). They are computed only when all three points are reliable in **every** frame of the cycle; otherwise the value is null with a reason. Elbow, stifle, shoulder and hip angles are always null, with the reason "no landmark". The brief's landmark check asks for "paw, wrist and elbow". With no elbow point, it checked thai, knee and paw instead.

## 3. Moving camera and 30 fps
- **How camera motion is estimated:** from the background.
  1. Corners are tracked with Lucas–Kanade optical flow and a forward–backward check, on half-resolution frames.
  2. The dog's bounding box is masked out.
  3. The **ground band below the dog** is tried first, because ground points are at the dog's depth and so avoid parallax from the distant trees.
  4. If too few points are found, the full frame is used.
  5. A **similarity transform** (translation, rotation, scale) is fitted with RANSAC (seeded, so it is deterministic), and the transforms are chained back to frame 0.
- **How it is used:** paw positions are mapped into that ground frame, and speed is measured there. Frames with fewer than 15 inliers are flagged, and a cycle touching one is rejected (`camera_motion_unreliable`).
- **How it was checked:**
  - On a synthetic scene panning at a known 12 px/frame, the estimate recovers the pan, measured at 12.04.
  - On real clips, a planted paw moves a median **315 px on screen but 24 px in the ground frame** over a stance (clip A; clip B: 264 → 29). That is 5% of body length (`validation/camera_check.md`).
  - Without compensation no paw would ever count as planted, because the camera pans 23–28 px/frame.
- **Not handled:** burned-in captions. They move with the screen, not the ground, and RANSAC treats them as outliers.

## 4. Quality gate and verdict
- **Clip-level checks:**
  - The analysis runs on the longest window in which the body points are reliable.
  - The clip is a **side view** only when, in at least 60% of frames, the body axis is under 35° and the horizontal neck-to-tail distance is at least 0.9 × leg length.
  - A clip that fails gets `needs_clearer_recording` and **an empty cycle list**, not zeros.
- **Cycle-level reject reasons:**
  - `out_of_frame`, `occluded`, `low_confidence`, `excess_interpolation`;
  - `marker_switch`: a paw jumping more than 0.35 body lengths in one frame, or the left and right paws merging for a sustained run;
  - `impossible_duration`, `camera_motion_unreliable`, `outlier`: more than 3.5 MAD from the limb's median, applied only once there are at least 4 cycles.
- **Thresholds are not invented clinical values.** They are quality limits written in seconds or body lengths, and all of them can be changed per rerun.
- **Results on the clips:**

| clip | verdict | cycles found / accepted | main rejections |
|---|---|---|---|
| A | usable | 15 / 7 | out_of_frame 4, marker_switch 3, outlier 1 |
| B | usable | 18 / 16 | out_of_frame 2 |
| C | needs_clearer_recording | 0 | dog_not_tracked: the dog's back half is outside the frame in every frame (`validation/clip_C_analysis.md`) |
| front (34–38 s) | needs_clearer_recording | 0 | not_side_view |

## 5. Validation (clip A)
- **Foot events** (`validation/clip_A_events.md`):
  - 26 events were marked by eye from frame crops; the user checked 5 and corrected 1.
  - **Lift-offs:** front legs match within about one frame; back legs come 1–3 frames early.
  - **Strikes are detected about 3 frames (≈100 ms) late on every leg.** Contact needs the paw's ground speed to fall below the threshold, and the paw keeps settling for a few frames after it touches down.
  - **Consequence:** cycle durations are unbiased, because the same offset applies at both ends. Stance times and duty factor are biased low by roughly 100–200 ms (about 100 ms from the late strikes, plus the early back-leg lift-offs).
  - **Not tuned:** raising the threshold to 1.5 BL/s cuts the strike lag to 50–80 ms. It was left untuned, because fitting it to one 3.7 s clip marked partly by the developer would be overfitting.
- **Landmarks:** the user checked 120 points on 10 frames (`validation/clip_A_landmark_check.md`).
  - **17% of visible points are wrong.** That is about 1 in 4 paws and knees, against 2 of 40 thai points.
  - The far legs are wrong about twice as often as the near legs. Errors cluster in the frames where the legs overlap.
  - This is why the `marker_switch` and outlier rules exist, and it is the main limit on the numbers.

## 6. Backend, versions, AI guardrails
- **Jobs:** run in a worker thread outside the request. States are queued → running → done | failed (with the error), and a failed job can be retried. On restart, jobs that were `running` go back to `queued`.
- **Versions** are immutable rows: a rerun with new params creates version n+1. Reviews are an append-only log, applied when a version is read, so a review never rewrites a version.
- **Numerical tolerance: exact.** The camera RANSAC is seeded, every step is deterministic, and outputs are rounded to 1 ms and 0.001. The same input and params give an identical JSON, which `test_same_input_same_metrics` and the end-to-end test assert.
- **The LLM (Gemini 2.5 Flash) sees only a small facts dictionary.** A clip that is not usable has no gait numbers in its facts.
- **Number check:** every number in the output must appear in the facts within half a unit of its displayed rounding. Percentages may match a fraction × 100. Number words count as numbers. A distance unit after a number is always rejected.
- **Language check:** one list, `ai/terms.py`, in English, Hinglish and Devanagari.
  - **False positives are avoided by:** word boundaries (so "painting" and "Spain" pass), an allowed-phrase list ("not a diagnosis"), and Devanagari-aware boundaries.
  - **Evasions are caught by:** spelled-out words (l-i-m-p) are folded back together before matching.
- **Failure path:** a failed check regenerates once, then falls back to a deterministic template. Unchecked text is never shown.
- **Questions** about diagnosis, treatment, comparison or distance are refused in code **before** the LLM is called, with the vet share link.
- **Tests:** 81 in total, including 24 routing cases and attack cases.
- **Eval:** in `validation/ai_eval.md`. It caught one comparison question ("like other huskies his age") that reached the LLM; the pattern was fixed and a test added.

## 7. Trade-offs, and what I would do next
**Trade-offs**
- **Pose runs in Colab, not inside the job.** Inference is slow and needs a GPU, so the upload takes video + landmark CSV. A real product would run the adapter on a GPU worker.
- **A low cutoff (6 Hz) and a speed-only contact rule** trade timing accuracy (the ~100 ms strike lag) for robustness to landmark jitter.
- **No relabelling of near and far legs.** Merges are rejected instead of being "fixed", because a wrong fix produces confident wrong numbers.

**Next steps**
1. Use **human marks from a second person** on clips A and B, then fit the contact threshold or a fixed strike offset on one clip and test it on the other.
2. Add a **vertical-velocity / height cue** for contact, to cut the strike lag.
3. Try **video adaptation** (SuperAnimal `video_adapt=True`) or a small fine-tune on dog-walking frames, to reduce near/far leg swaps.
4. Run pose **inside the worker** on a GPU, so the upload needs only the video.
5. Do the multi-session comparison (stretch), gated on matching capture conditions.
