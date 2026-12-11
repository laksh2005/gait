# AI use

## Tools and what they wrote
- **Claude Code (Anthropic, Claude Opus 5.5).** Used as a pair programmer throughout.
  - **Code:** wrote almost all of it (pipeline, backend, web app, AI layer, tests), plus the Colab notebook and the scripts in `scripts/`.
  - **Docs:** drafted the README, WORKFLOW.md, the validation write-ups and this note.
  - **Design input:** helped read the paper and the brief.
  - **Validation help:** made the first pass of the clip A foot-event marks, by eye from enlarged frame crops, before looking at what the pipeline detected.
- **Gemini 2.5 Flash** (Google AI Studio free tier). The runtime LLM for the owner summary, the vet note and Q&A. Each call's model, tokens and latency are logged, and cost is logged as 0.
- **DeepLabCut SuperAnimal-Quadruped.** The pretrained pose model, run in Colab. It is a model, not a coding assistant, but it is an AI system whose output the app relies on.

## What I checked myself, and how
- **Planning and direction.** I chose the stack (React + Vite, FastAPI + SQLite), the pose route (Colab) and Gemini. I asked for the code to stay simple and for WORKFLOW.md, and reviewed the plan before any code was written.
- **Pose.** I ran the Colab notebook on clips A, B, C and the front-view clip, and placed the landmark files.
- **Landmark check (clip A, 10 frames, 120 points).** I looked at every overlay picture and listed each point that was wrong or hidden. The result (17% of visible points wrong) is mine. Claude only typed my notes into the CSV.
- **Foot-event marks.** I checked 5 of Claude's 26 marks against the frames. Four were right. One (`FR,off,86`) I judged to be a strike, and it was corrected. The marks are therefore AI-drafted and partly human-checked, and `validation/clip_A_events.md` says so.
- **Running it.** I ran the app, uploaded clips, and looked at the report, the overlay and the summary.
- **Tests.** 81 tests run against the real code paths: synthetic dog + panning camera, guardrail attack cases, end to end. They are how most of Claude's code was checked.

## AI output that was rejected, and why
- **Paper constants copied as-is.** These were the 18 Hz low-pass (impossible at 30 fps) and a 0.5 px/frame contact rule. They were replaced by fps-aware settings and a threshold in body lengths per second.
- **A `marker_switch` rule that fired on normal leg crossings.** Near and far paws legitimately pass each other. The rule now needs a sustained merge.
- **Guardrail holes found by the tests.** Each one was fixed in code and kept as a test:
  - "favouring his left leg" was not refused;
  - "mg" doses were not caught;
  - "how long is his paw on the ground" was wrongly refused as a distance question;
  - a parameter value (0.6) passed the number check in an unusable clip's summary;
  - a refusal's own wording and the share-link URL failed the number check.
- **The eval found one more hole.** "Is he walking like other huskies his age?" reached the LLM instead of being refused. The first fix (`other \w+s`) would also have refused "why were the other steps left out?", so it was narrowed and both cases became tests.
- **A Gemini summary of about 250 words that read like a form.** The prompt was tightened, and a length limit (170 words) was added to the checks.
- **Templates that said "four legs" and "30 FPS-class".** These are numbers the facts do not contain, so they were removed.
- **The first front-view clip (5–9 s) showed the wrong dog.** I checked a contact sheet and moved it to 34–38 s.
- **Threshold tuning on Claude's own marks.** A sweep showed a higher contact threshold would reduce the strike lag. Tuning on marks the AI made on one short clip would be circular, so the defaults were kept and the bias was documented.
