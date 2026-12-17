"""API for the Campaign QC Agent."""

from __future__ import annotations

import base64
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..agents.campaign_qc import CampaignInput, QCReport
from ..agents.campaign_qc.examples import BANNER_SAMPLES, banner_settings, example_campaigns
from ..agents.campaign_qc.rules import score_checks
from ..agents.campaign_qc.schemas import Channel, DiscountType
from ..agents.onboarding.prompts import BANNER_PROMPT
from ..images import valid_image
from ..llm import LLMError
from ..monitoring import client_ip, track_run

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
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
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


# ---------------------------------------------------------------- banner check
BANNER_DIR = Path(__file__).resolve().parents[2] / "data" / "banner_samples"
SKIP_FOR_BANNERS = {"length", "opt_out"}  # a banner is an image inside a message; those checks are for the message


class BannerInput(BaseModel):
    sample_id: str | None = None
    image: str | None = Field(None, description="data:image/...;base64,... (PNG, JPEG or WEBP)")
    banner_text: str | None = Field(None, max_length=2000, description="The banner's text, for rules-only mode")
    merchant_name: str = Field(..., min_length=1, max_length=120)
    discount_type: DiscountType = DiscountType.none
    discount_value: float | None = Field(None, ge=0)
    original_price: float | None = Field(None, ge=0)
    final_price: float | None = Field(None, ge=0)
    promo_code: str | None = Field(None, max_length=40)
    start_date: date | None = None
    end_date: date | None = None
    use_llm: bool = True


@router.get("/banner-samples")
def banner_samples() -> list[dict]:
    return [{"id": sid, "label": label, "description": desc, "image": f"{router.prefix}/banner-samples/{sid}.png",
             "text": (BANNER_DIR / f"{sid}.txt").read_text(encoding="utf-8"), "settings": banner_settings(sid)}
            for sid, (label, desc) in BANNER_SAMPLES.items()]


@router.get("/banner-samples/{sample_id}.png", include_in_schema=False)
def banner_png(sample_id: str) -> FileResponse:
    if sample_id not in BANNER_SAMPLES:
        raise HTTPException(404, "Unknown sample")
    return FileResponse(BANNER_DIR / f"{sample_id}.png", media_type="image/png")


@router.post("/banner")
def check_banner(body: BannerInput, request: Request) -> dict:
    """Read the text on a banner image with a vision LLM, then run the same rule checks on it."""
    state = request.app.state
    image, text = body.image, (body.banner_text or "").strip()
    if body.sample_id:
        if body.sample_id not in BANNER_SAMPLES:
            raise HTTPException(404, "Unknown sample")
        image = "data:image/png;base64," + base64.b64encode((BANNER_DIR / f"{body.sample_id}.png").read_bytes()).decode()
        text = text or (BANNER_DIR / f"{body.sample_id}.txt").read_text(encoding="utf-8").strip()
    if image and not valid_image(image):
        raise HTTPException(422, "Send a PNG, JPEG or WEBP image under 3 MB.")
    allow_llm = body.use_llm and state.llm.enabled and bool(image)
    if not allow_llm and not text:
        raise HTTPException(422, "Rules-only mode cannot read images. Type the banner's text, "
                                 "or turn on the LLM (LLM_API_KEY).")
    with track_run(state.settings.database_path, "campaign-qc", f"banner | {body.merchant_name}") as run:
        notes: list[str] = []
        read_by = "typed text"
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for the LLM, so the banner's text version was checked.")
        if allow_llm:
            try:
                resp = state.llm.chat_json(BANNER_PROMPT, "Read the text on this banner.", 0.0, images=[image])
                read = str(resp.data.get("text") or "").strip()
                run.llm_used, run.tokens_in, run.tokens_out = True, resp.tokens_in, resp.tokens_out
                if read:
                    text, read_by = read, "vision LLM"
                else:
                    notes.append("The LLM found no text on the banner.")
            except LLMError as exc:
                run.status = "degraded"
                notes.append(f"The LLM could not read the banner ({exc}).")
        elif body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: the banner's text version was checked instead of the image.")
        if not text:
            raise HTTPException(422, "No text to check. Type the banner's text.")
        campaign = CampaignInput(
            merchant_name=body.merchant_name, channel=Channel.whatsapp, message=text,
            discount_type=body.discount_type, discount_value=body.discount_value,
            original_price=body.original_price, final_price=body.final_price, promo_code=body.promo_code,
            start_date=body.start_date, end_date=body.end_date, run_llm_review=False,
        )
        result = state.campaign_qc.run(campaign, allow_llm=False)
        checks = [c for c in result["checks"] if c.id not in SKIP_FOR_BANNERS]
        verdict, score, counts = score_checks(checks)
        run.outcome = verdict
        return {"run_id": run.id, "banner_text": text, "read_by": read_by, "verdict": verdict, "score": score,
                "counts": counts, "checks": [c.model_dump() for c in checks], "llm_used": run.llm_used, "notes": notes}
