"""End-to-end happy path through the HTTP API: upload -> job -> report -> review -> re-run -> versions
-> summary -> refused question -> share link -> revoke -> restart keeps everything."""
import csv
import io

import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient

import synth
from ai import llm
from app import db, main, worker


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    video = tmp / "walk.mp4"
    raw = b"".join(np.ascontiguousarray(f).tobytes() for f in synth.frames())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s",
                    f"{synth.W}x{synth.H}", "-r", str(synth.FPS), "-i", "-", "-c:v", "libx264", "-crf", "12",
                    "-pix_fmt", "yuv420p", str(video)], input=raw, check=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, ["frame", "time_s", "landmark", "x_px", "y_px", "likelihood"])
    w.writeheader()
    w.writerows(synth.landmarks())
    return video, buf.getvalue()


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db.DATA_DIR = tmp_path_factory.mktemp("data")
    with TestClient(main.app) as c:
        yield c


def _upload(client, files, **form):
    video, csv_text = files
    return client.post("/api/analyses", data=form,
                       files={"video": ("walk.mp4", video.read_bytes(), "video/mp4"),
                              "landmarks": ("walk.csv", csv_text.encode(), "text/csv")})


def test_preflight_explains_problems(client, files):
    r = _upload(client, files, from_s=0, to_s=0.5)
    assert r.status_code == 422 and "at least 1 s" in r.json()["detail"]["problems"][0]
    r = client.post("/api/analyses", files={"video": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 422


def test_happy_path(client, files, monkeypatch):
    r = _upload(client, files)
    assert r.status_code == 201, r.text
    aid, job_id = r.json()["analysis_id"], r.json()["job_id"]
    assert worker.wait_for(job_id)["state"] == "done"
    assert client.get(f"/api/jobs/{job_id}").json()["timings"]["camera_s"] >= 0

    a = client.get(f"/api/analyses/{aid}").json()
    assert a["analysis_id"] == aid and a["version"] == 1 and a["verdict"]["status"] == "usable"
    assert {"source", "video", "params", "camera_motion", "landmark_map", "cycles", "totals"} <= a.keys()
    accepted = [c for c in a["cycles"] if c["accepted"]]
    before = a["totals"]["accepted"]

    # review: exclude one accepted cycle, counts update, name and time stored
    cid = accepted[0]["cycle_id"]
    r = client.post(f"/api/analyses/{aid}/cycles/{cid}/review", json={"decision": "exclude", "reason": "paw hidden", "by": "Dr Rao"})
    reviewed = r.json()
    assert reviewed["totals"]["accepted"] == before - 1
    cyc = next(c for c in reviewed["cycles"] if c["cycle_id"] == cid)
    assert cyc["review"]["by"] == "Dr Rao" and cyc["review"]["at"]

    # re-run with one changed parameter: new version, old one kept unchanged
    r = client.post(f"/api/analyses/{aid}/rerun", json={"params": {"lowpass_hz": 8}})
    assert r.json()["version"] == 2
    assert worker.wait_for(r.json()["job_id"])["state"] == "done"
    v1 = client.get(f"/api/analyses/{aid}?version=1").json()
    v2 = client.get(f"/api/analyses/{aid}?version=2").json()
    assert v1["params"]["lowpass_hz"] == 6 and v2["params"]["lowpass_hz"] == 8
    assert [v["version"] for v in client.get(f"/api/analyses/{aid}/versions").json()] == [1, 2]
    assert client.post(f"/api/analyses/{aid}/rerun", json={"params": {"bogus": 1}}).status_code == 422

    # same input, same params -> same metrics
    r = client.post(f"/api/analyses/{aid}/rerun", json={"params": {"lowpass_hz": 6}})
    worker.wait_for(r.json()["job_id"])
    v3 = client.get(f"/api/analyses/{aid}?version=3").json()
    assert [c["stance_s"] for c in v3["cycles"]] == [c["stance_s"] for c in v1["cycles"]]

    # summary and a refused question (LLM offline -> template; checks still reported)
    monkeypatch.setattr(llm, "generate", lambda *a, **k: (None, {"kind": "x", "model": "fake", "tokens_in": 0,
                        "tokens_out": 0, "latency_ms": 0, "cost_usd": 0.0, "error": "offline"}))
    s = client.post(f"/api/analyses/{aid}/summary", json={"version": 1}).json()
    assert s["checks"]["passed"] and s["source"] == "template"
    q = client.post(f"/api/analyses/{aid}/ask", json={"question": "Does he have arthritis?"}).json()
    assert q["refused"] and "/share/" in q["answer"]

    # share link: one version only, revocable
    share = client.post(f"/api/analyses/{aid}/share", json={"version": 1}).json()
    shared = client.get(f"/api/share/{share['token']}").json()
    assert shared["analysis"]["version"] == 1 and shared["summary"]["checks"]["passed"]
    assert client.get(f"/api/share/{share['token']}/video").status_code == 200
    assert client.delete(f"/api/analyses/{aid}/share", params={"token": share["token"]}).status_code == 200
    assert client.get(f"/api/share/{share['token']}").status_code == 404
    assert client.get("/api/share/not-a-token").status_code == 404


def test_restart_keeps_finished_analysis_and_requeues_running(client, files):
    aid = client.get("/api/analyses").json()[0]["id"]
    db.run("UPDATE jobs SET state='running' WHERE analysis_id=? AND version=1", aid)  # as if the server died mid-job
    with TestClient(main.app) as fresh:  # startup runs recovery again
        assert fresh.get(f"/api/analyses/{aid}?version=2").status_code == 200
        job = db.one("SELECT id FROM jobs WHERE analysis_id=? AND version=1", aid)
        assert worker.wait_for(job["id"])["state"] == "done"


def test_failed_job_can_be_retried(client, files):
    r = _upload(client, files)
    aid, job_id = r.json()["analysis_id"], r.json()["job_id"]
    worker.wait_for(job_id)
    db.run("UPDATE jobs SET state='failed', error='simulated' WHERE id=?", job_id)
    assert client.post(f"/api/jobs/{job_id}/retry").status_code == 200
    assert worker.wait_for(job_id)["state"] == "done"
    assert client.post(f"/api/jobs/{job_id}/retry").status_code == 409
