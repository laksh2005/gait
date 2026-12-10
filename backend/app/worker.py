"""Background job runner. One thread takes queued jobs from the jobs table, so analysis never runs inside a request.

Job states: queued -> running -> done | failed (with a reason). A failed job can be retried (back to queued).
Jobs left 'running' by a crash or restart are put back to 'queued' at startup.
"""
import threading
import time
import traceback

from gait import camera, pipeline
from gait.params import from_dict

from . import db

_wake = threading.Event()


def enqueue(analysis_id: str, version: int) -> str:
    job_id = db.new_id("job")
    db.run("INSERT INTO jobs (id, analysis_id, version, state, attempts, created_at) VALUES (?,?,?,?,?,?)",
           job_id, analysis_id, version, "queued", 0, db.now())
    _wake.set()
    return job_id


def retry(job_id: str) -> bool:
    with db.connect() as c:
        changed = c.execute("UPDATE jobs SET state='queued', error=NULL WHERE id=? AND state='failed'", (job_id,)).rowcount
    _wake.set()
    return bool(changed)


def recover() -> None:
    db.run("UPDATE jobs SET state='queued' WHERE state='running'")


def _claim() -> dict | None:
    with db.connect() as c:
        row = c.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created_at LIMIT 1").fetchone()
        if row is None:
            return None
        won = c.execute("UPDATE jobs SET state='running', started_at=?, attempts=attempts+1 WHERE id=? AND state='queued'",
                        (db.now(), row["id"])).rowcount
    return dict(row) if won else None


def process(job: dict) -> None:
    """Run the pipeline for one job and store the version's result."""
    a = db.one("SELECT * FROM analyses WHERE id=?", job["analysis_id"])
    lm = db.one("SELECT * FROM landmarks WHERE analysis_id=?", job["analysis_id"])
    v = db.one("SELECT * FROM versions WHERE analysis_id=? AND version=?", job["analysis_id"], job["version"])
    video = db.loads(a["video_meta"])
    params = from_dict(db.loads(v["params"]))
    analysis, tracks = pipeline.run(db.loads(lm["rows"]), camera.read_frames(a["video_path"]), video, params)
    result = pipeline.contract(analysis, a["id"], job["version"], a["clip_id"],
                               {**db.loads(a["source"]), **db.loads(lm["model_info"])})
    db.run("UPDATE versions SET result=?, tracks=? WHERE analysis_id=? AND version=?",
           db.dumps(result), db.dumps(tracks), a["id"], job["version"])
    db.run("UPDATE jobs SET state='done', finished_at=?, timings=? WHERE id=?",
           db.now(), db.dumps(analysis["timings_s"]), job["id"])


def _loop() -> None:
    while True:
        job = _claim()
        if job is None:
            _wake.wait(timeout=2)
            _wake.clear()
            continue
        try:
            process(job)
        except Exception as e:  # any failure is stored with its reason so the user sees it and can retry
            traceback.print_exc()
            db.run("UPDATE jobs SET state='failed', error=?, finished_at=? WHERE id=?",
                   f"{type(e).__name__}: {e}", db.now(), job["id"])


_started = False


def start() -> None:
    global _started
    recover()
    if not _started:
        _started = True
        threading.Thread(target=_loop, daemon=True, name="job-worker").start()


def wait_for(job_id: str, timeout: float = 120) -> dict:
    """Used by tests and the CLI: block until the job finishes."""
    end = time.time() + timeout
    while time.time() < end:
        job = db.one("SELECT * FROM jobs WHERE id=?", job_id)
        if job["state"] in ("done", "failed"):
            return job
        time.sleep(0.2)
    raise TimeoutError(job_id)
