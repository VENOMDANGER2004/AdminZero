"""API for the Campaign QC Agent."""

from __future__ import annotations

from fastapi import APIRouter, Request

from ..agents.campaign_qc import CampaignInput, QCReport
from ..agents.campaign_qc.examples import example_campaigns
from ..monitoring import track_run

router = APIRouter(prefix="/api/agents/campaign-qc", tags=["Campaign QC"])


@router.get("/examples")
def examples() -> list[dict]:
    return example_campaigns()


@router.post("/run", response_model=QCReport)
def run_campaign_qc(campaign: CampaignInput, request: Request) -> QCReport:
    state = request.app.state
    settings = state.settings
    summary = f"{campaign.channel.value} | {campaign.merchant_name} | {campaign.message[:80]}"

    with track_run(settings.database_path, "campaign-qc", summary) as run:
        notes: list[str] = []
        allow_llm = campaign.run_llm_review and state.llm.enabled
        if campaign.run_llm_review and not state.llm.enabled:
            notes.append("Rules-only mode: add LLM_API_KEY to the backend .env to turn on the language review.")
        if allow_llm:
            client_ip = request.client.host if request.client else "unknown"
            if not state.rate_limiter.allow(client_ip):
                allow_llm = False
                notes.append("Demo limit reached for language reviews, so only the rule checks ran. Try again later.")

        result = state.campaign_qc.run(campaign, allow_llm=allow_llm)
        notes += result.get("notes", [])

        run.outcome = result["verdict"]
        run.llm_used = result.get("llm_used", False)
        run.tokens_in = result.get("tokens_in", 0)
        run.tokens_out = result.get("tokens_out", 0)
        if result.get("llm_failed"):
            run.status = "degraded"
            run.add_note("LLM review failed; returned rule results only")

        return QCReport(
            run_id=run.id,
            verdict=result["verdict"],
            score=result["score"],
            counts=result["counts"],
            checks=result["checks"],
            llm_review=result.get("llm_review"),
            llm_used=run.llm_used,
            notes=notes,
        )
