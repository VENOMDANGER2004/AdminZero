"""API for the Adoption & Follow-up Agent."""

from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request

from .. import db
from ..agents.follow_up import Decision, DecisionResult, FollowUpRequest, FollowUpResult
from ..agents.follow_up.rules import FEATURE_INFO, PLAN_FEATURES
from ..monitoring import client_ip, track_run

router = APIRouter(prefix="/api/agents/follow-up-agent", tags=["Adoption & Follow-up Agent"])


@router.get("/options")
def options(request: Request) -> dict:
    """Filters for the page, and how many merchants use each feature their plan includes."""
    data = request.app.state.merchant_data
    merchants = data.all()
    adoption = []
    for f, info in FEATURE_INFO.items():
        eligible = [m for m in merchants if f in PLAN_FEATURES.get(m.plan, [])]
        adopted = sum(1 for m in eligible if m.features.get(f))
        adoption.append({"feature": f, "label": info["label"], "eligible": len(eligible), "adopted": adopted,
                         "benefit": info["benefit"]})
    return {
        "as_of": data.end.isoformat(),
        "features": [{"id": f, "label": i["label"]} for f, i in FEATURE_INFO.items()],
        "plans": {p: [FEATURE_INFO[f]["label"] for f in fs] for p, fs in PLAN_FEATURES.items()},
        "account_managers": sorted(Counter(m.account_manager for m in merchants)),
        "cities": sorted({m.city for m in merchants}),
        "adoption": adoption,
    }


@router.post("/run", response_model=FollowUpResult)
def run(body: FollowUpRequest, request: Request) -> FollowUpResult:
    state = request.app.state
    settings = state.settings
    filters = {"feature": body.feature, "account_manager": body.account_manager, "city": body.city,
               "plan": body.plan}
    summary = ", ".join(f"{k}={v}" for k, v in filters.items() if v) or "all merchants"
    with track_run(settings.database_path, "follow-up-agent", f"{body.channel} | {summary}") as run_rec:
        notes: list[str] = []
        allow_llm = body.use_llm and state.llm.enabled
        if body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: drafts use a fixed template. Add LLM_API_KEY for personal drafts.")
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for LLM drafts, so templates were used. Try again later.")
        result = state.follow_up_agent.run(filters, body.channel, body.limit, allow_llm=allow_llm)
        notes += result.get("notes", [])
        drafts = result.get("drafts", [])
        sel = result["selection"]
        run_rec.outcome = "drafts" if drafts else "no_candidates"
        run_rec.llm_used = result.get("llm_used", False)
        run_rec.tokens_in, run_rec.tokens_out = result.get("tokens_in", 0), result.get("tokens_out", 0)
        if result.get("llm_failed"):
            run_rec.status = "degraded"
        return FollowUpResult(
            run_id=run_rec.id, as_of=state.merchant_data.end.isoformat(), drafts=drafts, matched=sel.matched,
            skipped_new=sel.skipped_new, skipped_inactive=sel.skipped_inactive, fully_adopted=sel.fully_adopted,
            llm_used=run_rec.llm_used, notes=notes,
        )


@router.post("/decide", response_model=DecisionResult)
def decide(body: Decision, request: Request) -> DecisionResult:
    state = request.app.state
    settings = state.settings
    with track_run(settings.database_path, "follow-up-agent",
                   f"{body.decision} | {body.merchant_id} | {body.feature}") as run_rec:
        result = state.follow_up_agent.decide(body.merchant_id, body.feature, body.channel, body.subject,
                                              body.message, body.decision)
        status = result["status"]
        run_rec.outcome = {"queued": "edited_and_approved" if body.edited else "approved",
                           "rejected": "rejected", "blocked": "blocked"}[status]
        if status in ("queued", "rejected"):
            m = state.merchant_data.get(body.merchant_id)
            db.insert_outbox(settings.database_path, {
                "id": uuid.uuid4().hex[:12],
                "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "merchant_id": body.merchant_id,
                "business_name": m.business_name if m else body.merchant_id,
                "feature": body.feature,
                "channel": body.channel,
                "subject": body.subject,
                "message": body.message,
                "status": status,
            })
        return DecisionResult(run_id=run_rec.id, **result)


@router.get("/outbox")
def outbox(request: Request, limit: int = Query(20, ge=1, le=100)) -> list[dict]:
    return db.list_outbox(request.app.state.settings.database_path, limit)
