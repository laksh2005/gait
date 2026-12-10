"""SQLite storage. Everything a finished analysis needs is persisted, so a refresh or restart loses nothing.

Versions are immutable rows: a re-run adds a row, it never overwrites one. Reviews are an append-only
log applied when a version is read.
"""
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("OMELO_DATA_DIR", ROOT / "data"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
  id TEXT PRIMARY KEY, clip_id TEXT, created_at REAL, video_path TEXT,
  video_meta TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS landmarks (            -- raw pose output, shared by every version
  analysis_id TEXT PRIMARY KEY, model_info TEXT, rows TEXT);
CREATE TABLE IF NOT EXISTS versions (
  analysis_id TEXT, version INTEGER, params TEXT, created_at REAL,
  result TEXT, tracks TEXT,                       -- result: analysis JSON; tracks: raw/cleaned series, camera motion
  PRIMARY KEY (analysis_id, version));
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, analysis_id TEXT, version INTEGER, state TEXT, error TEXT, attempts INTEGER,
  created_at REAL, started_at REAL, finished_at REAL, timings TEXT);
CREATE TABLE IF NOT EXISTS reviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT, version INTEGER, cycle_id TEXT,
  decision TEXT, reason TEXT, by_name TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS shares (
  token TEXT PRIMARY KEY, analysis_id TEXT, version INTEGER, created_at REAL, revoked_at REAL);
CREATE TABLE IF NOT EXISTS summaries (
  analysis_id TEXT, version INTEGER, created_at REAL, result TEXT);
CREATE TABLE IF NOT EXISTS llm_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, analysis_id TEXT, version INTEGER, kind TEXT, model TEXT,
  tokens_in INTEGER, tokens_out INTEGER, latency_ms INTEGER, cost_usd REAL, error TEXT, checks_passed INTEGER);
"""


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATA_DIR / "omelo.db", timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as c:
        c.executescript(SCHEMA)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def now() -> float:
    return time.time()


def dumps(x) -> str:
    return json.dumps(x, separators=(",", ":"))


def loads(s):
    return json.loads(s) if s else None


def one(sql: str, *args) -> dict | None:
    with connect() as c:
        row = c.execute(sql, args).fetchone()
    return dict(row) if row else None


def all_rows(sql: str, *args) -> list[dict]:
    with connect() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def run(sql: str, *args) -> None:
    with connect() as c:
        c.execute(sql, args)
