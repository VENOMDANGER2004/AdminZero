"""Run tracking: every agent run is timed and logged for the Agent Console."""

from __future__ import annotations

import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterator

from . import db


def client_ip(request: Any) -> str:
    """The visitor's IP, for the demo rate limiter.

    Behind Vercel's proxy, request.client is the proxy itself, so every visitor would share one limit.
    Vercel sets x-real-ip and x-forwarded-for and overwrites any value a visitor sends, so they are
    trusted there. Anywhere else these headers could be forged, so the socket address is used.
    """
    if os.environ.get("VERCEL"):
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        real = request.headers.get("x-real-ip", "").strip() or forwarded
        if real:
            return real
    return request.client.host if request.client else "unknown"

log = logging.getLogger("adminzero.runs")


@dataclass
class RunRecord:
    agent: str
    input_summary: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    status: str = "success"
    outcome: str | None = None
    llm_used: bool = False
    tokens_in: int = 0
    tokens_out: int = 0
    note: str | None = None
    latency_ms: int = 0

    def add_note(self, text: str) -> None:
        self.note = f"{self.note}; {text}" if self.note else text


@contextmanager
def track_run(db_path: str, agent: str, input_summary: str = "") -> Iterator[RunRecord]:
    """Time a run and store it, even when the agent raises."""
    run = RunRecord(agent=agent, input_summary=input_summary[:200])
    start = time.perf_counter()
    try:
        yield run
    except Exception as exc:
        run.status = "error"
        run.add_note(f"{type(exc).__name__}: {exc}"[:300])
        raise
    finally:
        run.latency_ms = int((time.perf_counter() - start) * 1000)
        try:
            db.insert_run(
                db_path,
                {
                    "id": run.id,
                    "agent": run.agent,
                    "started_at": run.started_at,
                    "latency_ms": run.latency_ms,
                    "status": run.status,
                    "outcome": run.outcome,
                    "llm_used": int(run.llm_used),
                    "tokens_in": run.tokens_in,
                    "tokens_out": run.tokens_out,
                    "input_summary": run.input_summary,
                    "note": run.note,
                },
            )
        except Exception:  # logging must never break the agent
            log.exception("Could not store run %s", run.id)


class RateLimiter:
    """In-memory sliding window, keyed by visitor IP. Enough for a public demo."""

    def __init__(self, limit: int, window_s: int) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True
