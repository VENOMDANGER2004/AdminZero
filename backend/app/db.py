"""SQLite store for agent run logs (feeds the Agent Console)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_runs (
    id            TEXT PRIMARY KEY,
    agent         TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    latency_ms    INTEGER NOT NULL,
    status        TEXT NOT NULL,          -- success | degraded | error
    outcome       TEXT,                   -- agent-specific result, e.g. QC verdict
    llm_used      INTEGER NOT NULL DEFAULT 0,
    tokens_in     INTEGER NOT NULL DEFAULT 0,
    tokens_out    INTEGER NOT NULL DEFAULT 0,
    input_summary TEXT,
    note          TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_agent_time ON agent_runs (agent, started_at);
CREATE TABLE IF NOT EXISTS follow_up_outbox (
    id            TEXT PRIMARY KEY,
    decided_at    TEXT NOT NULL,
    merchant_id   TEXT NOT NULL,
    business_name TEXT NOT NULL,
    feature       TEXT NOT NULL,
    channel       TEXT NOT NULL,
    subject       TEXT,
    message       TEXT NOT NULL,
    status        TEXT NOT NULL           -- queued | rejected
);

CREATE TABLE IF NOT EXISTS onboarding_queue (
    id            TEXT PRIMARY KEY,
    submitted_at  TEXT NOT NULL,
    business_name TEXT NOT NULL,
    city          TEXT,
    category      TEXT,
    record        TEXT NOT NULL           -- the checked record as JSON
);
"""


def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: str) -> None:
    with closing(_connect(path)) as conn:
        conn.executescript(_SCHEMA)
        conn.commit()


def insert_run(path: str, run: dict[str, Any]) -> None:
    cols = ", ".join(run.keys())
    marks = ", ".join("?" for _ in run)
    with closing(_connect(path)) as conn:
        conn.execute(f"INSERT INTO agent_runs ({cols}) VALUES ({marks})", list(run.values()))
        conn.commit()


def list_runs(path: str, limit: int = 50, agent: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT * FROM agent_runs"
    params: list[Any] = []
    if agent:
        query += " WHERE agent = ?"
        params.append(agent)
    query += " ORDER BY started_at DESC LIMIT ?"
    params.append(limit)
    with closing(_connect(path)) as conn:
        return [dict(r) for r in conn.execute(query, params).fetchall()]


def agent_stats(path: str) -> list[dict[str, Any]]:
    query = """
    SELECT agent,
           COUNT(*)                                            AS runs,
           SUM(CASE WHEN status = 'success'  THEN 1 ELSE 0 END) AS success,
           SUM(CASE WHEN status = 'degraded' THEN 1 ELSE 0 END) AS degraded,
           SUM(CASE WHEN status = 'error'    THEN 1 ELSE 0 END) AS errors,
           ROUND(AVG(latency_ms))                              AS avg_latency_ms,
           SUM(llm_used)                                       AS llm_calls,
           SUM(tokens_in)                                      AS tokens_in,
           SUM(tokens_out)                                     AS tokens_out,
           MAX(started_at)                                     AS last_run_at
    FROM agent_runs
    GROUP BY agent
    ORDER BY runs DESC
    """
    with closing(_connect(path)) as conn:
        rows = [dict(r) for r in conn.execute(query).fetchall()]
    for r in rows:
        r["success_rate"] = round(100 * r["success"] / r["runs"], 1) if r["runs"] else 0.0
    return rows


def outcome_counts(path: str, agent: str) -> dict[str, int]:
    query = "SELECT outcome, COUNT(*) AS n FROM agent_runs WHERE agent = ? GROUP BY outcome"
    with closing(_connect(path)) as conn:
        return {r["outcome"] or "none": r["n"] for r in conn.execute(query, (agent,)).fetchall()}


def insert_outbox(path: str, row: dict[str, Any]) -> None:
    cols = ", ".join(row.keys())
    marks = ", ".join("?" for _ in row)
    with closing(_connect(path)) as conn:
        conn.execute(f"INSERT INTO follow_up_outbox ({cols}) VALUES ({marks})", list(row.values()))
        conn.commit()


def list_outbox(path: str, limit: int = 20) -> list[dict[str, Any]]:
    with closing(_connect(path)) as conn:
        rows = conn.execute("SELECT * FROM follow_up_outbox ORDER BY decided_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


def insert_onboarding(path: str, row: dict[str, Any]) -> None:
    with closing(_connect(path)) as conn:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        conn.execute(f"INSERT INTO onboarding_queue ({cols}) VALUES ({marks})", list(row.values()))
        conn.commit()


def list_onboarding(path: str, limit: int = 20) -> list[dict[str, Any]]:
    with closing(_connect(path)) as conn:
        rows = conn.execute("SELECT * FROM onboarding_queue ORDER BY submitted_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
