# omelo · canine gait analysis

A web app and backend that take a short side-view phone video of a dog walking and produce an honest, measured
movement report: foot events and step cycles per leg, timed the way Gill et al. (2025) do, behind a quality gate that
rejects what it cannot measure. An AI summary explains the result in plain words, and its guardrails (numbers and
language) are enforced in code.

- **Demo recording:** _link to be added_
- **How data flows:** [WORKFLOW.md](WORKFLOW.md) (diagrams)
- **Why it is built this way:** [ENGINEERING_NOTE.md](ENGINEERING_NOTE.md)
- **Results for clips A, B, C:** [results/](results/)

## Setup

Needs **Python 3.12**, **Node 20+** and **ffmpeg** (with `ffprobe`) on PATH. Pose inference runs in **Google Colab**
(free T4 GPU), because this was built on a laptop without a GPU.

```bash
# 1. backend
python -m venv .venv
.venv/Scripts/activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env              # then put your Gemini API key in .env (Google AI Studio, free tier)

# 2. the assessment video and clips (not in the repo; downloaded with yt-dlp into data/)
python scripts/get_clips.py       # data/clips/clip_A.mp4, clip_B, clip_C, clip_front

# 3. pose landmarks (Colab)
#    open colab/pose_superanimal.ipynb in Colab, Runtime -> T4 GPU, Run all, upload the clips from data/clips/,
#    then unzip the downloaded landmarks.zip into data/  (gives data/landmarks/clip_A.csv, ...)

# 4. run the API (terminal 1)
cd backend
uvicorn app.main:app --port 8000

# 5. run the web app (terminal 2)
cd frontend
npm install
npm run dev                       # open http://localhost:5173
```

Upload `data/clips/clip_A.mp4` on the home page. Its landmark file is found automatically by name in
`data/landmarks/`. For any other video, run the Colab notebook on it first and upload the CSV it produces
together with the video (optionally with a start and end time).

**Regenerate the results files** (same pipeline as the app, no server needed):

```bash
python backend/cli.py clip_A clip_B clip_C clip_front
```

**Tests:**

```bash
cd backend && pytest              # 81 tests: metrics, events, camera, gaps, quality gate, guardrails, end to end
```

## Architecture

The browser uploads a video and its landmark file to a FastAPI backend. The backend checks the upload in plain
words (preflight), stores it in SQLite and queues a job. A background worker thread runs the gait pipeline:
clean landmarks → estimate camera motion from the ground → paw speed over the ground → foot events → cycles → quality
gate → metrics. It stores the result as an immutable version. The React report reads versions, applies reviewer
decisions on read, and asks the AI layer for a summary or answers. The AI layer sees only a small facts set and checks
every number and word before anything is shown. Pose inference is behind an adapter (`backend/gait/pose.py`): today
it reads SuperAnimal-Quadruped output from Colab, and another model only has to produce the same rows.

```
backend/
  gait/   params · pose · landmarks · clean · camera · events · metrics · quality · pipeline   (pure analysis)
  ai/     terms (the one word list) · checks · facts · llm · summary · ask                     (guardrails)
  app/    main (API) · db (SQLite) · worker (jobs) · preflight (ffprobe/ffmpeg)               (web backend)
  cli.py  results/ files            tests/  synthetic dog + panning camera, guardrail attacks, end to end
frontend/src/  pages (Home, Report, Share) · components (overlay, plots, cycle table, summary, tech panel)
colab/  pose notebook     scripts/  clips, frame sheets, event validation, AI eval     validation/  hand marks
```

### Job states

```mermaid
stateDiagram-v2
    [*] --> queued: upload passes preflight, or a re-run
    queued --> running: worker thread claims it
    running --> done: result stored as an immutable version
    running --> failed: error stored with its reason
    failed --> queued: POST /api/jobs/:id/retry
    running --> queued: server restarted mid-job
    done --> [*]
```

## API as built

| Method | Path | Does |
|---|---|---|
| POST | `/api/analyses` | Multipart: `video`, optional `landmarks` (CSV), `landmarks_meta`, `from_s`, `to_s`, `clip_id`. Preflight, then returns `analysis_id`, `job_id`, `version`. 422 with `detail.problems` (plain words) if the video can't be used. |
| GET | `/api/analyses` | List analyses with latest version and job state |
| GET | `/api/jobs/:id` | Job status: `queued` · `running` · `done` · `failed` (+ `error`), attempts, per-step timings |
| POST | `/api/jobs/:id/retry` | Re-queue a failed job |
| GET | `/api/analyses/:id?version=n` | Analysis JSON (section 7.1 shape, reviews applied); latest finished version by default |
| GET | `/api/analyses/:id/versions` | All versions with params and job state |
| GET | `/api/analyses/:id/tracks?version=n` | Per-frame raw and cleaned landmarks, paw speed, contact, camera motion |
| GET | `/api/analyses/:id/video` | The (trimmed, re-encoded) clip |
| POST | `/api/analyses/:id/rerun` | Body `{params: {...}, base_version?}` → new version + job. Unknown or invalid params get 422. |
| POST | `/api/analyses/:id/cycles/:cycle_id/review` | Body `{decision: accept\|exclude, reason, by, version?}` → analysis with updated counts |
| POST | `/api/analyses/:id/summary` | Body `{version?}` → owner summary, vet note, `checks`, `source` (llm / llm_regenerated / template) |
| POST | `/api/analyses/:id/ask` | Body `{question, version?}` → `answer`, `refused`, `topic`, `checks`, `source` |
| POST | `/api/analyses/:id/share` | Body `{version?}` → read-only link to one version |
| GET | `/api/analyses/:id/shares` | Share links of this analysis (active and revoked) |
| DELETE | `/api/analyses/:id/share?token=…` | Revoke a link |
| GET | `/api/share/:token` (+ `/tracks`, `/video`) | What a link holder sees: that one version and its latest summary; no analysis id; 404 once revoked |

Every request is logged with method, path, status and duration. Every LLM call is logged (and stored in `llm_log`) with
model, tokens, latency and cost.

## Screenshots

Clip A, processed by the app: verdict, numbers, overlay and paw-speed plot.

![Report for clip A](docs/screenshots/report.png)

Cycle review: each step has its status and reject reason. BR-3 was excluded by a reviewer, whose name and reason are saved and recounted into the totals.

![Cycle review](docs/screenshots/cycle_review.png)

AI summary, as seen through the vet share link. Both checks passed, and the summary is labelled "written by AI".

![AI summary](docs/screenshots/share_summary.png)

## Validation

| check | result | file |
|---|---|---|
| Foot events vs hand marks (clip A) | strikes detected ~100 ms late on every leg; front lift-offs within ~1 frame | [validation/clip_A_events.md](validation/clip_A_events.md) |
| 10-frame landmark check (clip A) | 17% of visible points wrong, mostly far-side paws and knees | [validation/clip_A_landmark_check.md](validation/clip_A_landmark_check.md) |
| Camera motion on real footage | planted paw: 315 px on screen → 24 px in the ground frame | [validation/camera_check.md](validation/camera_check.md) |
| Difficult clip C | refused: the dog's back half is out of frame | [validation/clip_C_analysis.md](validation/clip_C_analysis.md) |
| AI eval (brief's 10 questions + 12 hard cases) | both checks 23/23, refusals as expected 22/22, fallback 0 | [validation/ai_eval.md](validation/ai_eval.md) |

## Data

- Assessment video: YouTube `O6fw4vmJz7I` ("Gait Assessment for Dogs"), used only for this assessment and not
  redistributed. Clips A, B, C are the brief's times. `clip_front` (34.0–38.0 s) is the wolfdog walking towards the
  camera, used to show that a non-side view is refused.
- No other videos were used.

## Credits

- Pose model: DeepLabCut SuperAnimal-Quadruped (`hrnet_w32`, Ye et al. 2024). Weights for academic, non-commercial use only.
- Method: Gill et al. (2025), *Gait tracking in dogs using DeepLabCut*, Applied Animal Behaviour Science 292, 106769.
- Visual style after [laksh1.me](https://laksh1.me). Theme toggle effect after [Skiper UI](https://skiper-ui.com/v1/skiper26)
  (skiper26, adapted from rudrodip/theme-toggle-effect).
