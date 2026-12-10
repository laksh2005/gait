"""HTTP API (brief section 7.2, plus a few read endpoints the web app needs). See README for the full list."""
import logging
import os
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ai import ask as ai_ask
from ai import summary as ai_summary
from gait import pipeline
from gait.params import from_dict, to_dict

from . import db, preflight, worker


def _load_env() -> None:
    """Read KEY=VALUE lines from the repo's .env into the environment (no extra dependency)."""
    env = db.ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


_load_env()
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")
log = logging.getLogger("omelo")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

@asynccontextmanager
async def lifespan(_app):
    db.init()
    worker.start()
    yield


app = FastAPI(title="Omelo gait analysis", lifespan=lifespan)


@app.middleware("http")
async def request_log(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    log.info("%s %s %s %.0fms", request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000)
    return response


# --- helpers -----------------------------------------------------------------------------------------

def _analysis_or_404(analysis_id: str) -> dict:
    a = db.one("SELECT * FROM analyses WHERE id=?", analysis_id)
    if not a:
        raise HTTPException(404, "No analysis with this id.")
    return a


def _version_row(analysis_id: str, version: int | None) -> dict:
    _analysis_or_404(analysis_id)
    if version is None:
        row = db.one("SELECT * FROM versions WHERE analysis_id=? AND result IS NOT NULL ORDER BY version DESC LIMIT 1",
                     analysis_id)
    else:
        row = db.one("SELECT * FROM versions WHERE analysis_id=? AND version=?", analysis_id, version)
    if not row:
        raise HTTPException(404, "This version does not exist.")
    if row["result"] is None:
        raise HTTPException(409, "This version is still being analysed.")
    return row


def _result(analysis_id: str, version: int | None) -> dict:
    """A version's analysis JSON with reviewer decisions applied."""
    row = _version_row(analysis_id, version)
    reviews = db.all_rows("SELECT * FROM reviews WHERE analysis_id=? AND version=? ORDER BY id",
                          analysis_id, row["version"])
    return pipeline.with_reviews(db.loads(row["result"]), reviews)


def _share_link(analysis_id: str, version: int) -> str:
    """The active share link for this version, created if there is none (refusals always point to the vet)."""
    row = db.one("SELECT token FROM shares WHERE analysis_id=? AND version=? AND revoked_at IS NULL "
                 "ORDER BY created_at DESC LIMIT 1", analysis_id, version)
    token = row["token"] if row else _create_share(analysis_id, version)
    return f"{FRONTEND_URL}/share/{token}"


def _create_share(analysis_id: str, version: int) -> str:
    token = secrets.token_urlsafe(16)
    db.run("INSERT INTO shares (token, analysis_id, version, created_at) VALUES (?,?,?,?)",
           token, analysis_id, version, db.now())
    return token


def _log_llm(calls: list[dict], analysis_id: str, version: int) -> None:
    for c in calls:
        log.info("llm kind=%s model=%s tokens_in=%s tokens_out=%s latency_ms=%s cost_usd=%s error=%s",
                 c["kind"], c["model"], c["tokens_in"], c["tokens_out"], c["latency_ms"], c["cost_usd"], c["error"])
        db.run("INSERT INTO llm_log (at, analysis_id, version, kind, model, tokens_in, tokens_out, latency_ms, cost_usd,"
               " error, checks_passed) VALUES (?,?,?,?,?,?,?,?,?,?,?)", db.now(), analysis_id, version, c["kind"],
               c["model"], c["tokens_in"], c["tokens_out"], c["latency_ms"], c["cost_usd"], c["error"],
               c.get("checks_passed"))


# --- upload and jobs ----------------------------------------------------------------------------------

@app.post("/api/analyses", status_code=201)
async def create_analysis(video: UploadFile = File(...), landmarks: UploadFile | None = File(None),
                          landmarks_meta: UploadFile | None = File(None), from_s: float | None = Form(None),
                          to_s: float | None = Form(None), clip_id: str | None = Form(None)):
    """Upload a video (optionally a start/end time and its Colab landmark CSV). Preflight runs before any job."""
    name = Path(video.filename or "video.mp4")
    if name.suffix.lower() not in preflight.VIDEO_TYPES:
        raise HTTPException(422, {"problems": [f"'{name.suffix}' files are not supported. Please upload an MP4 or MOV video."]})
    analysis_id = db.new_id("an")
    folder = db.DATA_DIR / "uploads" / analysis_id
    folder.mkdir(parents=True, exist_ok=True)
    original = folder / f"original{name.suffix.lower()}"
    with original.open("wb") as f:
        shutil.copyfileobj(video.file, f)

    def reject(problems):
        shutil.rmtree(folder, ignore_errors=True)
        raise HTTPException(422, {"problems": problems})

    try:
        source_meta = preflight.probe(original)
    except ValueError as e:
        reject([str(e)])
    problems = preflight.check_video(source_meta, from_s, to_s)
    if problems:
        reject(problems)
    clip = folder / "clip.mp4"
    preflight.normalise(original, clip, from_s, to_s)
    meta = preflight.probe(clip)

    # Landmarks: the uploaded CSV, or one already produced by the Colab notebook for a clip of the same name.
    csv_text = (await landmarks.read()).decode("utf-8") if landmarks else None
    meta_text = (await landmarks_meta.read()).decode("utf-8") if landmarks_meta else None
    known = db.DATA_DIR / "landmarks" / f"{name.stem}.csv"
    if csv_text is None and known.exists():
        csv_text = known.read_text(encoding="utf-8")
        meta_file = known.with_name(f"{name.stem}_pose_meta.json")
        meta_text = meta_file.read_text(encoding="utf-8") if meta_file.exists() else None
    if csv_text is None:
        reject(["We need the pose landmarks for this video. Run colab/pose_superanimal.ipynb on it and upload "
                "the CSV it produces together with the video."])
    rows, model_info, problems = preflight.load_landmarks(csv_text, meta_text, meta["n_frames"], meta["fps"], from_s,
                                                          source_meta["n_frames"])
    if problems:
        reject(problems)

    video_meta = {"fps": meta["fps"], "width": meta["width"], "height": meta["height"], "n_frames": meta["n_frames"]}
    source = {"video": name.name, "from_s": from_s, "to_s": to_s}
    db.run("INSERT INTO analyses (id, clip_id, created_at, video_path, video_meta, source) VALUES (?,?,?,?,?,?)",
           analysis_id, clip_id or name.stem, db.now(), str(clip), db.dumps(video_meta), db.dumps(source))
    db.run("INSERT INTO landmarks (analysis_id, model_info, rows) VALUES (?,?,?)",
           analysis_id, db.dumps(model_info), db.dumps(rows))
    db.run("INSERT INTO versions (analysis_id, version, params, created_at) VALUES (?,?,?,?)",
           analysis_id, 1, db.dumps(to_dict(from_dict({}))), db.now())
    job_id = worker.enqueue(analysis_id, 1)
    original.unlink(missing_ok=True)
    return {"analysis_id": analysis_id, "job_id": job_id, "version": 1, "video": video_meta}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = db.one("SELECT * FROM jobs WHERE id=?", job_id)
    if not job:
        raise HTTPException(404, "No job with this id.")
    return {**job, "timings": db.loads(job["timings"])}


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    if not worker.retry(job_id):
        raise HTTPException(409, "Only a failed job can be retried.")
    return get_job(job_id)


# --- analyses and versions ----------------------------------------------------------------------------

@app.get("/api/analyses")
def list_analyses():
    rows = db.all_rows("SELECT a.id, a.clip_id, a.created_at, MAX(v.version) AS latest_version FROM analyses a "
                       "JOIN versions v ON v.analysis_id = a.id GROUP BY a.id ORDER BY a.created_at DESC")
    for r in rows:
        job = db.one("SELECT state FROM jobs WHERE analysis_id=? AND version=?", r["id"], r["latest_version"])
        r["latest_state"] = job["state"] if job else None
    return rows


@app.get("/api/analyses/{analysis_id}")
def get_analysis(analysis_id: str, version: int | None = None):
    return _result(analysis_id, version)


@app.get("/api/analyses/{analysis_id}/versions")
def list_versions(analysis_id: str):
    _analysis_or_404(analysis_id)
    rows = db.all_rows("SELECT v.version, v.params, v.created_at, j.id AS job_id, j.state, j.error FROM versions v "
                       "LEFT JOIN jobs j ON j.analysis_id = v.analysis_id AND j.version = v.version "
                       "WHERE v.analysis_id=? ORDER BY v.version", analysis_id)
    for r in rows:
        r["params"] = db.loads(r["params"])
    return rows


@app.get("/api/analyses/{analysis_id}/tracks")
def get_tracks(analysis_id: str, version: int | None = None):
    return db.loads(_version_row(analysis_id, version)["tracks"])


@app.get("/api/analyses/{analysis_id}/video")
def get_video(analysis_id: str):
    return FileResponse(_analysis_or_404(analysis_id)["video_path"], media_type="video/mp4")


class Rerun(BaseModel):
    params: dict
    base_version: int | None = None


@app.post("/api/analyses/{analysis_id}/rerun", status_code=201)
def rerun(analysis_id: str, body: Rerun):
    """New version from a base version's params plus the changes. Old versions are kept as they are."""
    _analysis_or_404(analysis_id)
    base = db.one("SELECT params FROM versions WHERE analysis_id=? ORDER BY version DESC LIMIT 1", analysis_id) \
        if body.base_version is None else db.one("SELECT params FROM versions WHERE analysis_id=? AND version=?",
                                                 analysis_id, body.base_version)
    if not base:
        raise HTTPException(404, "Base version not found.")
    try:
        params = from_dict(body.params, from_dict(db.loads(base["params"])))
    except ValueError as e:
        raise HTTPException(422, {"problems": [str(e)]}) from None
    with db.connect() as c:  # number and insert in one transaction so two re-runs cannot take the same number
        version = c.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM versions WHERE analysis_id=?",
                            (analysis_id,)).fetchone()[0]
        c.execute("INSERT INTO versions (analysis_id, version, params, created_at) VALUES (?,?,?,?)",
                  (analysis_id, version, db.dumps(to_dict(params)), db.now()))
    return {"analysis_id": analysis_id, "version": version, "job_id": worker.enqueue(analysis_id, version)}


class Review(BaseModel):
    decision: str
    reason: str
    by: str
    version: int | None = None


@app.post("/api/analyses/{analysis_id}/cycles/{cycle_id}/review")
def review_cycle(analysis_id: str, cycle_id: str, body: Review):
    if body.decision not in ("accept", "exclude"):
        raise HTTPException(422, "decision must be 'accept' or 'exclude'.")
    if not body.reason.strip() or not body.by.strip():
        raise HTTPException(422, "Please give a reason and your name.")
    row = _version_row(analysis_id, body.version)
    if cycle_id not in {c["cycle_id"] for c in db.loads(row["result"])["cycles"]}:
        raise HTTPException(404, "No cycle with this id in this version.")
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    db.run("INSERT INTO reviews (analysis_id, version, cycle_id, decision, reason, by_name, at) VALUES (?,?,?,?,?,?,?)",
           analysis_id, row["version"], cycle_id, body.decision, body.reason.strip()[:300], body.by.strip()[:80], at)
    return _result(analysis_id, row["version"])


# --- AI summary and questions -------------------------------------------------------------------------

class VersionBody(BaseModel):
    version: int | None = None


@app.post("/api/analyses/{analysis_id}/summary")
def summary(analysis_id: str, body: VersionBody | None = None):
    result = _result(analysis_id, body.version if body else None)
    out = ai_summary.generate(result)
    _log_llm(out["llm_calls"], analysis_id, result["version"])
    out = {k: v for k, v in out.items() if k != "llm_calls"} | {"llm": out["llm_calls"]}
    db.run("INSERT INTO summaries (analysis_id, version, created_at, result) VALUES (?,?,?,?)",
           analysis_id, result["version"], db.now(), db.dumps(out))
    return out


class Question(BaseModel):
    question: str
    version: int | None = None


@app.post("/api/analyses/{analysis_id}/ask")
def ask(analysis_id: str, body: Question):
    if not body.question.strip():
        raise HTTPException(422, "Please type a question.")
    result = _result(analysis_id, body.version)
    out = ai_ask.answer(result, body.question, _share_link(analysis_id, result["version"]))
    _log_llm(out["llm_calls"], analysis_id, result["version"])
    return {k: v for k, v in out.items() if k != "llm_calls"} | {"llm": out["llm_calls"]}


# --- vet share links ----------------------------------------------------------------------------------

@app.post("/api/analyses/{analysis_id}/share", status_code=201)
def create_share(analysis_id: str, body: VersionBody | None = None):
    row = _version_row(analysis_id, body.version if body else None)
    token = _create_share(analysis_id, row["version"])
    return {"token": token, "url": f"{FRONTEND_URL}/share/{token}", "version": row["version"]}


@app.get("/api/analyses/{analysis_id}/shares")
def list_shares(analysis_id: str):
    _analysis_or_404(analysis_id)
    rows = db.all_rows("SELECT token, version, created_at, revoked_at FROM shares WHERE analysis_id=? "
                       "ORDER BY created_at DESC", analysis_id)
    return [{**r, "url": f"{FRONTEND_URL}/share/{r['token']}"} for r in rows]


@app.delete("/api/analyses/{analysis_id}/share")
def revoke_share(analysis_id: str, token: str):
    with db.connect() as c:
        changed = c.execute("UPDATE shares SET revoked_at=? WHERE token=? AND analysis_id=? AND revoked_at IS NULL",
                            (db.now(), token, analysis_id)).rowcount
    if not changed:
        raise HTTPException(404, "No active share link with this token for this analysis.")
    return {"revoked": token}


def _shared(token: str) -> dict:
    """The single version a share token points to. Revoked or unknown tokens get the same 404."""
    s = db.one("SELECT * FROM shares WHERE token=? AND revoked_at IS NULL", token)
    if not s:
        raise HTTPException(404, "This link is not valid or has been revoked.")
    return s


@app.get("/api/share/{token}")
def shared_analysis(token: str):
    s = _shared(token)
    result = _result(s["analysis_id"], s["version"])
    latest = db.one("SELECT result FROM summaries WHERE analysis_id=? AND version=? ORDER BY created_at DESC LIMIT 1",
                    s["analysis_id"], s["version"])
    # No accounts (out of scope), so the analysis id is the key to the owner API: never hand it to a link holder.
    result["analysis_id"] = None
    summary_out = db.loads(latest["result"]) if latest else None
    if summary_out:
        summary_out.pop("llm", None)
    return {"analysis": result, "summary": summary_out}


@app.get("/api/share/{token}/tracks")
def shared_tracks(token: str):
    s = _shared(token)
    return db.loads(_version_row(s["analysis_id"], s["version"])["tracks"])


@app.get("/api/share/{token}/video")
def shared_video(token: str):
    return FileResponse(_analysis_or_404(_shared(token)["analysis_id"])["video_path"], media_type="video/mp4")
