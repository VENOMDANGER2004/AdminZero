"""Agent Console API: monitoring data for every agent."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from .. import db
from ..agents import AGENTS

router = APIRouter(prefix="/api", tags=["Console"])


@router.get("/agents")
def list_agents() -> list[dict]:
    return AGENTS


@router.get("/console/stats")
def stats(request: Request) -> dict:
    path = request.app.state.settings.database_path
    per_agent = db.agent_stats(path)
    totals = {
        "runs": sum(a["runs"] for a in per_agent),
        "llm_calls": sum(a["llm_calls"] or 0 for a in per_agent),
        "tokens": sum((a["tokens_in"] or 0) + (a["tokens_out"] or 0) for a in per_agent),
        "errors": sum(a["errors"] or 0 for a in per_agent),
    }
    return {
        "totals": totals,
        "agents": per_agent,
        "campaign_qc_verdicts": db.outcome_counts(path, "campaign-qc"),
        "report_agent_outcomes": db.outcome_counts(path, "report-agent"),
        "outcomes": {a["agent"]: db.outcome_counts(path, a["agent"]) for a in per_agent},
    }


@router.get("/console/runs")
def runs(request: Request, limit: int = Query(50, ge=1, le=500), agent: str | None = None) -> list[dict]:
    return db.list_runs(request.app.state.settings.database_path, limit=limit, agent=agent)
