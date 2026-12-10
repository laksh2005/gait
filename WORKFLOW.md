# How data flows through the project

Five pictures, from the big picture down. Each box names the file that does the work.
GitHub renders these Mermaid diagrams directly.

## 1. The whole system

```mermaid
flowchart LR
    YT["YouTube video"] -->|"scripts/get_clips.py<br/>yt-dlp + ffmpeg"| CLIPS["data/clips/*.mp4"]
    CLIPS -->|"upload to Colab"| COLAB["colab/pose_superanimal.ipynb<br/>SuperAnimal-Quadruped on GPU"]
    COLAB -->|"landmarks.zip"| LM["data/landmarks/*.csv<br/>frame, time_s, landmark, x_px, y_px, likelihood"]

    subgraph WEB["Browser · frontend/"]
        UP["Upload page<br/>pages/Home.jsx"]
        REP["Report page<br/>pages/Report.jsx"]
        SH["Vet share page<br/>pages/Share.jsx"]
    end

    subgraph API["Backend · backend/app/"]
        MAIN["main.py<br/>HTTP API"]
        PRE["preflight.py<br/>checks + trim"]
        WK["worker.py<br/>background jobs"]
        DB[("SQLite<br/>db.py")]
    end

    PIPE["Gait pipeline<br/>backend/gait/"]
    AI["AI layer<br/>backend/ai/"]
    LLM["Gemini API"]

    CLIPS --> UP
    LM --> UP
    UP -->|"POST /api/analyses"| MAIN
    MAIN --> PRE
    PRE -->|"ok: save + queue job"| DB
    PRE -.->|"problems in plain words"| UP
    DB --> WK
    WK --> PIPE
    PIPE -->|"analysis JSON + tracks"| DB
    DB --> MAIN
    MAIN -->|"GET /api/analyses/:id"| REP
    REP -->|"summary / ask"| MAIN
    MAIN --> AI
    AI <--> LLM
    MAIN -->|"GET /api/share/:token<br/>one version only"| SH
    CLI["backend/cli.py"] --> PIPE
    PIPE --> RES["results/clip_*.json<br/>results/clip_*_cycles.csv"]
```

## 2. Inside the gait pipeline (`backend/gait/pipeline.py`)

```mermaid
flowchart TD
    A["Raw landmarks<br/>pose.py · CsvPoseAdapter"] --> B["Clean each landmark<br/>clean.py · clean_track<br/>drop likelihood below 0.6, fill gaps up to 0.1 s, flag the rest"]
    B --> C["Keep longest stretch where neck and tail are tracked<br/>clean.py · longest_run"]
    V["Video frames<br/>camera.py · read_frames"] --> D
    A -->|"dog bounding box, to mask the dog out"| D["Camera motion per frame<br/>camera.py · estimate<br/>Lucas-Kanade on the ground band + RANSAC"]
    C --> E["Move points into ground coordinates<br/>camera.py · to_reference"]
    D --> E
    E --> F["Smooth: median, then low-pass<br/>clean.py · smooth<br/>cut-off capped at 0.4 x fps"]
    F --> G["Paw speed over the ground<br/>in body lengths per second"]
    G --> H["Contact = speed below threshold<br/>events.py · contact, events"]
    H --> I["Cycles: strike, off, next strike<br/>events.py · cycles"]
    I --> J{"Quality gate<br/>quality.py · review_cycle"}
    J -->|"reliable"| K["Metrics<br/>metrics.py · stance, swing, cycle, duty factor"]
    J -->|"unreliable"| R["Rejected with one reason<br/>out_of_frame, occluded, marker_switch, ..."]
    K --> L["Joint ROM only if all 3 points reliable<br/>metrics.py · joint_angle"]
    K --> O["Outlier check across steps<br/>quality.py · mark_outliers"]
    O --> M{"Clip verdict<br/>quality.py · verdict"}
    R --> M
    M -->|"side view, enough steps"| U["usable"]
    M -->|"otherwise"| N["needs_clearer_recording<br/>not a side view: no cycles at all"]
```

## 3. A job's life (`backend/app/worker.py`)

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

## 4. Versions and reviews

```mermaid
flowchart LR
    V1["version 1<br/>default params<br/>(kept unchanged)"] -->|"POST /rerun lowpass_hz=8"| V2["version 2<br/>params changed"]
    RV["Reviewer: accept / exclude a cycle<br/>name, reason, time"] -->|"append to reviews table"| LOG[("reviews log")]
    V1 --> READ["Read a version<br/>pipeline.with_reviews"]
    LOG --> READ
    READ -->|"counts and verdict recomputed"| OUT["Analysis JSON shown in the report"]
```

## 5. AI summary and questions, with guardrails in code (`backend/ai/`)

```mermaid
flowchart TD
    Q["Owner question"] --> CL{"ask.py · classify<br/>terms.py patterns"}
    CL -->|"diagnosis, treatment,<br/>comparison, distance"| REF["Fixed refusal + vet share link<br/>no LLM call"]
    CL -->|"in scope"| F
    S["Summary request"] --> F["facts.py · build<br/>small facts set; no gait numbers<br/>when the clip is not usable"]
    F --> G["llm.py · Gemini<br/>logs model, tokens, latency, cost"]
    G --> C{"checks.py<br/>number_check + language_check<br/>(+ length for summaries)"}
    C -->|"pass"| SHOW["Shown with check results"]
    C -->|"fail"| G2["Regenerate once,<br/>told what failed"]
    G2 --> C2{"checks again"}
    C2 -->|"pass"| SHOW
    C2 -->|"fail or LLM down"| T["Deterministic template<br/>summary.py · template<br/>passes both checks by construction"]
    T --> SHOW
    REF --> C3["checks run on refusals too"] --> SHOW
```
