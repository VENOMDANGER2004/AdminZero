"""API for the Win-back Agent."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from ..agents.win_back.rules import ACTIONS
from ..monitoring import client_ip, track_run

router = APIRouter(prefix="/api/agents/win-back-agent", tags=["Win-back Agent"])


class PlanRequest(BaseModel):
    merchant_id: str
    use_llm: bool = True


@router.get("/at-risk")
def at_risk(request: Request, band: Literal["high", "medium", "low", "all"] = "all",
            limit: int = Query(20, ge=1, le=100)) -> dict:
    state = request.app.state
    agent = state.win_back_agent
    with track_run(state.settings.database_path, "win-back-agent", f"score merchants ({band})") as run:
        scored = agent.score_all()
        counts = {b: sum(1 for s in scored if s["band"] == b) for b in ("high", "medium", "low")}
        if band != "all":
            scored = [s for s in scored if s["band"] == band]
        run.outcome = "scored"
        return {
            "run_id": run.id,
            "as_of": state.merchant_data.end.isoformat(),
            "counts": counts,
            "model": {**agent.model.metrics, "coefficients": agent.model.coefficients()},
            "merchants": [{**s, "drivers": s["drivers"][:3]} for s in scored[:limit]],
        }


@router.post("/plan")
def plan(body: PlanRequest, request: Request) -> dict:
    state = request.app.state
    if state.merchant_data.get(body.merchant_id) is None:
        raise HTTPException(404, f"Unknown merchant {body.merchant_id}")
    with track_run(state.settings.database_path, "win-back-agent", f"plan | {body.merchant_id}") as run:
        notes: list[str] = []
        allow_llm = body.use_llm and state.llm.enabled
        if body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: the plan and message come from the playbook templates.")
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for LLM plans, so the rule-based plan was used.")
        r = state.win_back_agent.plan(body.merchant_id, allow_llm=allow_llm)
        notes += r.get("notes", [])
        run.outcome = "plan"
        run.llm_used = r.get("llm_used", False)
        run.tokens_in, run.tokens_out = r.get("tokens_in", 0), r.get("tokens_out", 0)
        if r.get("llm_failed"):
            run.status = "degraded"
        m = r["merchant"]
        return {
            "run_id": run.id,
            "merchant": m.public(),
            "probability": r["probability"],
            "drivers": r["drivers"][:4],
            "actions": [{"id": a, **ACTIONS[a]} for a in r["actions"]],
            "talking_points": r["talking_points"],
            "message": r["message"],
            "written_by": r["written_by"],
            "checks": r["checks"],
            "llm_used": run.llm_used,
            "notes": notes,
        }
