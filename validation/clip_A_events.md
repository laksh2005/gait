# Clip A: foot-event timing vs hand marks

**How the marks were made.** Claude marked them by eye from enlarged, frame-numbered crops of the paw area, before looking at what the pipeline detected, and the user then checked five of them (see *Human check* below and AI_USE.md).
- **What counts as an event:** a *strike* is the first frame the paw touches the ground; an *off* is the first frame the toe has clearly left it.
- **Which leg is which:** the dog walks to the left, so its left legs (FL, BL) are the ones nearer the camera.
- **Back legs, frames 0–50:** not marked. The back legs run off the right edge of the frame there and the near and far legs overlap, so those marks would have been guesses.

**What was compared.** Each hand-marked event is matched to the nearest detected event for the same limb and event type, within 5 frames. A positive error means the pipeline is later than the hand mark. This run used the default params (`contact_speed_bl_per_s` 0.6, `lowpass_hz` 6).

```
python scripts/validate_events.py validation/clip_A_hand_events.csv results/clip_A.json
```

| limb | event | hand-marked | matched (≤5 fr) | mean error ms | mean abs error ms | max abs ms | matched in accepted cycles |
|---|---|---|---|---|---|---|---|
| back_left | off | 2 | 2 | -100 | 100 | 100 | 2 |
| back_left | strike | 3 | 3 | +111 | 111 | 167 | 3 |
| back_right | off | 2 | 1 | -33 | 33 | 33 | 1 |
| back_right | strike | 2 | 2 | +133 | 133 | 133 | 2 |
| front_left | off | 4 | 4 | -8 | 25 | 33 | 3 |
| front_left | strike | 5 | 5 | +107 | 107 | 133 | 5 |
| front_right | off | 3 | 3 | -44 | 44 | 67 | 1 |
| front_right | strike | 5 | 4 | +83 | 83 | 100 | 2 |

cycles found 15, accepted 7, rejected 8 {'outlier': 1, 'marker_switch': 3, 'out_of_frame': 4}

**Reading it**
- **Strikes:** the pipeline marks them **about 3 frames (~100 ms) late, on every leg**.
  - Contact is defined as "paw ground speed below a threshold". After touching down, the paw keeps settling for a few frames, and the 6 Hz low-pass smears the stop, so the speed drops below the threshold only after the toe has landed.
  - Part of the gap may also be in the hand marks: from 30 fps frames it is hard to tell "just touching" from "still descending".
- **Lift-offs:** front-leg lift-offs agree within about one frame. Back-leg lift-offs come about 1–3 frames early.
- **Effect on the metrics:**
  - Stance durations come out short by roughly 3 to 6 frames, i.e. 100–200 ms: about 100 ms from the late strike, plus another frame or more on the back legs from the early lift-off.
  - Duty factors are biased low by about the same amount.
  - Cycle durations are unaffected, because the offset is the same at both ends of a cycle.

**Sensitivity check (not used to tune).** Two settings were tried:
- `contact_speed_bl_per_s` 0.6 → 1.5: the strike lag drops from about 100 ms to about 50–80 ms.
- `lowpass_hz` 6 → 10: changes little.

The defaults were kept. Fitting the thresholds to marks Claude made itself on a single 3.7 s clip would be overfitting, and the bias is documented here instead. The next step would be a second set of human marks, then tuning the threshold or adding a fixed strike offset.

**Human check.** The user checked five marks against the frames: `FR off 8`, `BL strike 102`, `FL strike 56`, `FL strike 83` and `FR 86`. Four were right. `FR,off,86` was wrong: the user judged it to be a **strike**, so it was changed to `FR,strike,86` and the table above was re-run.
- **Open question:** the far front paw now has strikes at 70, 86 and 95 with no lift-off between 70 and 86, and 86 is only 9 frames before 95, much shorter than the ~27-frame cycle on every other stride. The 86 mark is probably still doubtful, or the strike at 70 is. The mark could not be checked further.
- **Effect:** the 86 strike has no matching detected event, so it counts as unmatched. The other numbers are unchanged. With only 5 of 26 marks checked by a person, the table is a first estimate, not a verified measurement.
