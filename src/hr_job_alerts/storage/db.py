"""SQLite state. One row per posting (source, source_job_id); `notify_state` is the whole idempotency story:
pending -> sent (alerted once), seeded (known before we started alerting), held (storm guard), expired (too old to alert)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..timeutil import iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  kind TEXT NOT NULL,                      -- fast | audit | seed
  started TEXT NOT NULL,
  finished TEXT,
  window_s INTEGER,
  status TEXT NOT NULL DEFAULT 'running',  -- running | ok | partial | failed
  items INTEGER NOT NULL DEFAULT 0,        -- records returned by the source
  matched INTEGER NOT NULL DEFAULT 0,      -- of those, HR titles in Morocco
  new_count INTEGER NOT NULL DEFAULT 0,
  cost_usd REAL,                           -- estimated: items x price per job
  error TEXT
);
CREATE TABLE IF NOT EXISTS postings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  source_job_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  company TEXT,
  location TEXT,
  city TEXT,
  posted_date TEXT,                        -- date-only, informational: "new" is first_seen, never this
  family TEXT NOT NULL,                    -- primary family
  families TEXT NOT NULL,                  -- JSON list, primary first
  first_seen TEXT NOT NULL,                -- UTC
  last_seen TEXT NOT NULL,
  first_run_id INTEGER REFERENCES runs(id),
  first_run_kind TEXT NOT NULL,
  notify_state TEXT NOT NULL,              -- pending | sent | seeded | held | expired
  notified_at TEXT,
  notify_attempts INTEGER NOT NULL DEFAULT 0,
  late_catch INTEGER NOT NULL DEFAULT 0,   -- first seen by an audit sweep, not by a fast poll
  UNIQUE (source, source_job_id)
);
CREATE INDEX IF NOT EXISTS idx_postings_state ON postings(notify_state);
CREATE TABLE IF NOT EXISTS kv (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated TEXT NOT NULL
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    return con


@dataclass
class PostingRow:
    source: str
    source_job_id: str
    url: str
    title: str
    company: str | None
    location: str | None
    city: str | None
    posted_date: str | None
    families: list[str]


# ------------------------------------------------------------------ runs
def start_run(con, source: str, kind: str, window_s: int | None, now: datetime) -> int:
    cur = con.execute("INSERT INTO runs(source, kind, started, window_s) VALUES (?,?,?,?)", (source, kind, iso(now), window_s))
    con.commit()
    return cur.lastrowid


def finish_run(con, run_id: int, now: datetime, *, status: str, items=0, matched=0, new_count=0, cost_usd=None, error=None):
    con.execute("UPDATE runs SET finished=?, status=?, items=?, matched=?, new_count=?, cost_usd=?, error=? WHERE id=?",
                (iso(now), status, items, matched, new_count, cost_usd, (error or None) and error[:500], run_id))
    con.commit()


def last_run(con, source: str, *, kinds: tuple[str, ...] | None = None, statuses: tuple[str, ...] | None = None):
    q, args = "SELECT * FROM runs WHERE source=?", [source]
    if kinds:
        q += f" AND kind IN ({','.join('?' * len(kinds))})"
        args += list(kinds)
    if statuses:
        q += f" AND status IN ({','.join('?' * len(statuses))})"
        args += list(statuses)
    return con.execute(q + " ORDER BY id DESC LIMIT 1", args).fetchone()


# ------------------------------------------------------------------ postings
def upsert_postings(con, run_id: int, kind: str, rows: list[PostingRow], *, silent: bool, now: datetime) -> list[int]:
    """Idempotent: the same (source, source_job_id) never creates a second row. Returns the ids of NEW rows only."""
    new_ids: list[int] = []
    for p in rows:
        state = "seeded" if silent else "pending"
        cur = con.execute(
            "INSERT OR IGNORE INTO postings(source, source_job_id, url, title, company, location, city, posted_date, family, families,"
            " first_seen, last_seen, first_run_id, first_run_kind, notify_state, late_catch) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (p.source, p.source_job_id, p.url, p.title, p.company, p.location, p.city, p.posted_date, p.families[0],
             json.dumps(p.families), iso(now), iso(now), run_id, kind, state, int(kind == "audit" and not silent)))
        if cur.rowcount == 1:
            new_ids.append(cur.lastrowid)
        else:
            con.execute("UPDATE postings SET last_seen=? WHERE source=? AND source_job_id=?", (iso(now), p.source, p.source_job_id))
    con.commit()
    return new_ids


def pending(con, source: str | None = None) -> list[sqlite3.Row]:
    q = "SELECT * FROM postings WHERE notify_state='pending'" + (" AND source=?" if source else "") + " ORDER BY first_seen, id"
    return con.execute(q, [source] if source else []).fetchall()


def held(con) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM postings WHERE notify_state='held' ORDER BY first_seen, id").fetchall()


def mark_sent(con, posting_id: int, now: datetime) -> None:
    con.execute("UPDATE postings SET notify_state='sent', notified_at=? WHERE id=?", (iso(now), posting_id))
    con.commit()


def bump_attempts(con, posting_id: int) -> None:
    con.execute("UPDATE postings SET notify_attempts = notify_attempts + 1 WHERE id=?", (posting_id,))
    con.commit()


def set_state(con, ids: list[int], state: str, now: datetime | None = None) -> None:
    if ids:
        con.executemany("UPDATE postings SET notify_state=?, notified_at=COALESCE(?, notified_at) WHERE id=?",
                        [(state, iso(now) if (now and state == "sent") else None, i) for i in ids])
        con.commit()


# ------------------------------------------------------------------ key/value state
def kv_get(con, key: str, default=None):
    r = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def kv_set(con, key: str, value, now: datetime) -> None:
    con.execute("INSERT INTO kv(key, value, updated) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                (key, json.dumps(value), iso(now)))
    con.commit()
