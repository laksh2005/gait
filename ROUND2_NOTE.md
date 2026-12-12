# Round 2: Dr. Anubha's gait parameters

This note answers three questions:
1. Which of the vet's parameters the current system can provide.
2. What was added today for clips A and B.
3. How to get the rest.

All values compare the dog with itself, either left vs right or stride vs stride. There are no centimetres, no diagnosis, and no clinical thresholds.

**Categories used:**
- **(a)** already measured.
- **(b)** measurable with the current pose model (SuperAnimal-Quadruped, 30 fps phone video).
- **(c)** needs landmarks this model doesn't have, or a different model.
- **(d)** not possible from a single side-view phone video.

## 1. The list, sorted

**A. Temporal**

| parameter | cat. | reasoning |
|---|---|---|
| stance duration per limb | a | Foot strike to foot off, from paw speed relative to the ground. |
| swing duration per limb | a | Foot off to the next strike. |
| stride duration | a | Strike to the next strike of the same paw (`cycle_s`). |
| cadence | b → **built** | 60 / stride duration. Reported as strides per minute. |
| duty factor | a | Stance / stride, per cycle. |
| stride-to-stride variability | b → **built** | The coefficient of variation of stride duration, per limb. At 30 fps it is limited by timing resolution (see section 2). |

**B. Spatial**

| parameter | cat. | reasoning |
|---|---|---|
| stride length | b → **built** | Paw position at strike → next strike, in the camera-compensated ground frame, in body lengths. |
| step length (left paw → right paw) | b | The same ground-frame positions at the strikes of opposite paws. Not built: the far paw is tracked worse, so it needs its own check first. |
| walking speed | b → **built** | Stride length / stride duration, in body lengths per second. |
| paw placement | b (fore-aft) / d (sideways) | Where a hind paw lands relative to the same side's front-paw print can be read along the walking line. Not built. Sideways placement is depth, which a side view cannot see. |
| step width | d | The sideways distance between paws is along the camera's line of sight. |
| paw clearance | b | Peak paw height in swing above its stance height, in body lengths, in the ground frame. Not built. The paw point is the paw centre, not the toe, so it measures paw lift, not toe clearance. |
| limb movement symmetry | b → **built** | Left vs right stance, swing, duty factor and stride length, each with a margin. |

**C. Kinematic**

| parameter | cat. | reasoning |
|---|---|---|
| joint flexion / extension | a (carpus, tarsus, approx.) / c (shoulder, elbow, hip, stifle) | Carpus and tarsus come from the model's "knee" points: a 2D projected angle. Peak flexion and extension are the minimum and maximum of the angle already computed, and the other four joints have no landmark. |
| joint range of motion | a / c | Same split. Carpal ROM is often null because the front "knee" point is below 0.6 confidence in 20–50% of frames. Tarsal ROM is available on clip B (38–55°). |
| head bobbing | b | Vertical nose or eye motion relative to the withers (`neck_base`) over each stride, compared between left and right forelimb stance. Those points are tracked at 0.9+ confidence. Not built. This is the first one I would add (section 2). |
| pelvic displacement | c | Needs tuber sacrale / tuber coxae points. `tail_base` moves with the tail, so it is only a proxy. |
| abnormal spinal or trunk movements | c (vertical) / d (lateral) | Spine points `back_base` and `back_middle` have median confidence 0.28–0.71, too low to use. Lateral bending is not visible from the side. |
| compensatory body movements | c / d | Head bob (b) and pelvic hike (c) cover the vertical part. Lateral weight shift needs a front or back view. |

**D. Abnormal gait indicators (feasibility)**

| indicator | cat. | reasoning |
|---|---|---|
| unilateral asymmetry | b → **built** | The left vs right table, flagged only when the difference is bigger than its margin. |
| bilateral asymmetry | d | When both sides change together, nothing within one video changes. It needs the dog's own earlier recordings as a baseline. |
| shortened strides | b (partial) | Per-stride length and the dog's own spread are built. "Shortened" against a reference needs a baseline recording, not a population norm. |
| reduced limb contact duration | a / b | Stance per limb plus the left vs right comparison. |
| paw dragging | b | Paw clearance near zero through swing. Not built. |
| knuckling | c | Needs toe and dorsal-paw points (metacarpal or metatarsal, phalanges) and a higher frame rate. |
| limb circumduction | d | An outward swing arc lies in the depth direction. It needs a front or back view. |
| bunny hopping | b → **built** | Limb phase: when the right hind paw lands, as a share of the left hind stride. 0.5 means alternating; near 0 means landing together. |
| irregular / uncoordinated movement | b (partial) | Stride variability and limb-phase spread are built. Both are limited by 30 fps. |
| intermittent limb skipping | b | One limb missing a strike while the others continue. Not built, and the quality gate would currently **reject** such a stride as `impossible_duration` or `outlier` (section 2). |
| apparent non-weight-bearing gait | b | A limb with no stance phases while the others step. Today this shows up only as "too few strides" for that limb. It needs an explicit rule. |

## 2. What was added for clips A and B

**Code:**
- `backend/gait/compare.py`: one file, 97 lines.
- `stride_length_bl` on every cycle, in both the JSON and the CSV.
- A `comparison` block in `results/clip_*.json`. The read path recomputes it after reviewer decisions.
- A "left vs right, stride vs stride" table in the report.
- Tests in `backend/tests/test_compare.py`: 5 tests covering a symmetric walk (no flags), a small vs a big difference, too few strides, and a bunny-hop phase.

**How each value is reported**
- Value = mean over accepted strides; `n` = number of strides.
- Margin = the larger of the statistical 95% margin and a measurement floor. The statistical margin is Student's t × SD / √n, because n is 3–5.
- The two measurement floors come from this project's own validation:
  - **Event timing: 2 frames (67 ms).** In `validation/clip_A_events.md`, after the constant ~100 ms strike lag, events scatter by about ±1–2 frames. The constant lag cancels in a left-right difference; the scatter does not.
  - **Paw position: 0.1 body length.** In `validation/camera_check.md`, a planted paw still drifts about 0.05 body lengths per stance after camera compensation. The floor doubles that, because both ends of a stride carry it.
- A left-right difference is **flagged only if |difference| > √(margin_L² + margin_R²)**.
- A value is null with a reason when fewer than 3 strides are available.

**Results**

| | clip A | clip B |
|---|---|---|
| strides per minute | 72 ± 6 (n 7) | 80 ± 7 (n 16) |
| speed (body lengths/s) | 1.81 ± 0.12 | 1.98 ± 0.19 |
| stride length FL / FR | 1.44 ± 0.20 / null (1 stride) | 1.52 ± 0.19 / 1.52 ± 0.23 |
| stride length BL / BR | null (2) / null (1) | 1.44 ± 0.80 / 1.44 ± 0.35 |
| front limb phase | null (1 pair) | 0.49 ± 0.09 |
| hind limb phase | null (2 pairs) | 0.51 ± 0.09 |
| left vs right (stance, swing, duty, stride length) | all null: the right legs have 1 accepted stride each | **no flags**: differences ≤ 0.015 s (timing), 0.007 (duty), 0.009 body length (stride); margins 0.10–0.20 s and 0.30–0.87 body length |
| stride CV per limb | FL 0.02 ± 0.08; others null | 0.07–0.12, margins 0.12–0.16 |

**What this means, honestly**
- **Clip B is symmetric** within what we can resolve. Its limb phases are close to 0.5, so it is not bunny hopping.
- **Clip A cannot be compared.** That is correct, not a failure: 8 of its 15 strides were rejected, mostly the far and back legs leaving the frame.
- **The resolution is coarse.** With 3–5 strides at 30 fps, only a left-right stance difference larger than about 0.1–0.2 s, or roughly 25–50% of stance, can be flagged. Stride CV margins are larger than the CVs themselves. Normal dogs are commonly reported at a few percent, which is below what 30 fps can resolve, so variability is currently "not distinguishable from measurement error", not "regular".
- **The near and far legs are not tracked equally.** The landmark check found 13/56 far-limb points wrong vs 6/58 near-limb points. A flagged left-right difference from one pass could be partly a tracking effect. The fix is in section 3.

**Not built today, and how I would build each**
- **Head bob** (first priority, the classic forelimb lameness sign):
  - In the ground frame, take nose height minus withers (`neck_base`) height, in body lengths, per stride.
  - Compare its value during left vs right forelimb stance with the same margin rule.
  - Validate by checking that the head trace is flat on a synthetic clip and periodic on clip B.
- **Paw clearance and dragging:**
  - Take the peak of the paw's ground-frame height during swing, minus its stance height, in body lengths. Flag a stride as near-zero when the peak is inside the 0.1 body-length floor.
- **Step length and fore-aft paw placement:**
  - Take ground-frame strike positions of the opposite or ipsilateral paw. These are the same positions as stride length, paired differently.
- **Skipping and non-weight-bearing:**
  - The quality gate currently treats an odd stride as bad data. A gait report must not hide the abnormality it is looking for. I would:
    - keep the rejected stride but mark it "possible skipped step" when the other three limbs keep a regular rhythm through it;
    - report "no stance detected on this limb while the others stepped N times" instead of only "too few strides".
  - This is the most important design change from this round.

## 3. Getting the (c) and (d) parameters

### Missing anatomical points, in clinical priority

1. **Elbow and stifle.** These are the commonest sites of canine orthopaedic disease: elbow dysplasia and cranial cruciate ligament rupture. Their flexion and extension are what a vet palpates and watches, and they are 2 of the paper's 6 joint angles.
2. **Shoulder (greater tubercle) and hip (greater trochanter).** These make each limb a proper segment chain, so the angles become the paper's angles rather than approximations. Hip dysplasia and osteoarthritis show up here.
3. **Pelvis (tuber sacrale, tuber coxae) and withers (T1).** These give pelvic displacement (hip hike, the hind-limb counterpart of head bob) and a reliable trunk line.
4. **Carpus and tarsus done properly, plus metacarpal, metatarsal and toe.** Today's carpus and tarsus are the model's "knee" points, which are approximate. With distal points we would get knuckling and correct carpal and tarsal angles.

### How to get them, and what works commercially

Licences were checked on 12 Dec 2026, from the GitHub API and the Hugging Face model card:
- **SuperAnimal-Quadruped weights:** "Modified MIT", academic non-commercial only. These **cannot ship**, and fine-tuning them gives derived weights under the same restriction. They are fine for this prototype only.
- **DeepLabCut code:** LGPL-3.0. Training our own model on our own labels gives weights we own.
- **MMPose (RTMPose)** and **ViTPose:** Apache-2.0, commercial-friendly.
- **AP-10K dataset:** CC-BY-4.0, commercial use with attribution. Its 17 points include shoulder, elbow, hip and knee (stifle) for each limb, but no carpus or tarsus.
- **Ultralytics YOLO-pose:** AGPL-3.0. Using it in a hosted product would require opening our code or buying their enterprise licence. Avoid it.

**Recommended path**
1. **Our own labelled dataset with the full paper landmark set.**
   - Phone videos of 50–100 dogs covering breeds, coat colours and lengths, and sizes.
   - About 1,500–2,000 frames labelled, sampled for variety in pose, lighting and leg overlap.
   - Labelled by trained annotators with an anatomy guide written with Dr. Anubha. Points under fur are judged from palpable landmarks, so a vet reviews a subset.
2. **Train RTMPose (Apache-2.0) or DeepLabCut (LGPL) from an ImageNet-pretrained backbone, not from SuperAnimal.** Pre-train on AP-10K for the points it has, then fine-tune on our labels.
3. **Active learning loop:** label → train → find frames where the model is unsure → label those. This usually beats labelling more random frames.
4. **Keep the adapter.** The pipeline already isolates the pose model behind `CsvPoseAdapter` and a landmark map, so a new model is a new adapter plus a new map. Nothing downstream changes.

**Proving the points are accurate**
- **Hold-out split by dog, not by frame**, so the test dogs were never seen in training.
- **Per-landmark error in body lengths, and PCK at 0.05 and 0.1 body length.** The bar is **human-vs-human agreement**: two annotators label the same 200 frames, and the model is good enough when its error is inside the gap between them.
- **Joint-angle error in degrees**, because that is what reaches the report. Use Bland–Altman against angles from annotator-labelled frames.
- **One stronger check:** a small session with skin markers over the joints, on 5–10 dogs filmed at once by the phone and a high-speed camera. Skin markers move over bone too, so report it as agreement, not ground truth.
- **Downstream:** re-run this project's event and landmark checks (`validation/`) with the new model.

**Rough cost** (estimates; hours are firmer than money)

| item | effort | rough cost |
|---|---|---|
| recording 50–100 dogs | a few clinic days | mostly staff time |
| labelling ~2,000 frames × ~20 points | ~1–2 min per frame → 35–70 annotator hours, plus ~10 vet hours of review | depends on annotator rate; the largest cost |
| second annotator on 200 frames (agreement) | ~5 hours | small |
| training and iteration | tens of GPU hours on a cloud GPU | well under $100 |
| marker validation session | 1–2 days with a vet | clinic and camera time |

### (d): the recording setup that makes them possible

- **A second pass towards and away from the camera**, or a second phone in front. This gives step width, circumduction, lateral trunk and pelvic sway, and lateral weight shift. The same pipeline applies with a front-view landmark map.
- **Walk the dog past in both directions.** Each side is then the near side once, which removes the near/far tracking bias from the left-right comparison. This matters most for what was built today.
- **60–120 fps.** Most phones can record this. The 2-frame timing floor drops from 67 ms to 17–33 ms, which is what stride variability and knuckling need.
- **A phone on a tripod at about hip height, side-on, 3–4 m away, with 4–6 strides in view**, on a flat non-slip surface with a loose lead.
  - This mostly removes the camera-motion problem, and it keeps the back legs in frame, the main reason clip A lost strides.
- **Repeat recordings in the same setup over time**, so a dog can be compared with its own baseline. That is the only honest route to bilateral changes and "shortened" strides without population norms.
- **Optional: a known-length marker on the floor.** That would allow real distances, which this project deliberately does not report.
