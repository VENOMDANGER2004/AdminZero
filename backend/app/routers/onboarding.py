"""API for the Onboarding Document Agent."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .. import db
from ..agents.onboarding import SAMPLES, sample_image_url, sample_text
from ..agents.onboarding.graph import SAMPLE_DIR
from ..agents.onboarding.rules import FIELDS, LABELS, verdict
from ..images import valid_image
from ..monitoring import client_ip, track_run

router = APIRouter(prefix="/api/agents/onboarding-agent", tags=["Onboarding Document Agent"])


class ExtractBody(BaseModel):
    sample_id: str | None = None
    image: str | None = Field(None, description="data:image/...;base64,... (PNG, JPEG or WEBP)")
    text: str | None = Field(None, max_length=20_000)
    use_llm: bool = True


class SubmitBody(BaseModel):
    fields: dict[str, str | None]
    items: list[dict] = Field(default_factory=list, max_length=100)


@router.get("/samples")
def samples() -> dict:
    return {"samples": [{"id": sid, "label": label, "description": desc, "image": f"{router.prefix}/samples/{sid}.png",
                         "text": sample_text(sid)} for sid, (label, desc) in SAMPLES.items()],
            "fields": [{"id": f, "label": LABELS[f]} for f in FIELDS]}


@router.get("/samples/{sample_id}.png", include_in_schema=False)
def sample_png(sample_id: str) -> FileResponse:
    if sample_id not in SAMPLES:
        raise HTTPException(404, "Unknown sample")
    return FileResponse(SAMPLE_DIR / f"{sample_id}.png", media_type="image/png")


@router.post("/extract")
def extract(body: ExtractBody, request: Request) -> dict:
    state = request.app.state
    image, text = body.image, body.text
    if body.sample_id:
        if body.sample_id not in SAMPLES:
            raise HTTPException(404, "Unknown sample")
        image, text = sample_image_url(body.sample_id), sample_text(body.sample_id)
    if image and not valid_image(image):
        raise HTTPException(422, "Send a PNG, JPEG or WEBP image under 3 MB.")
    if not image and not (text or "").strip():
        raise HTTPException(422, "Send an image of the document, or paste its text.")
    allow_llm = body.use_llm and state.llm.enabled
    if not allow_llm and not (text or "").strip():
        raise HTTPException(422, "Rules-only mode cannot read images. Paste the document's text instead, "
                                 "or turn on the LLM (LLM_API_KEY).")
    label = body.sample_id or ("image" if image else "text")
    with track_run(state.settings.database_path, "onboarding-agent", f"extract {label}") as run:
        notes: list[str] = []
        if body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: the document's text was read with regular expressions.")
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for the LLM, so the text was read with rules.")
                if not (text or "").strip():
                    raise HTTPException(429, "Demo limit reached. Try again in a few minutes, or paste the text.")
        r = state.onboarding_agent.run(image=image if allow_llm else None, text=text, allow_llm=allow_llm)
        notes += r.get("notes", [])
        run.outcome = r["verdict"]
        run.llm_used = r.get("llm_used", False)
        run.tokens_in, run.tokens_out = r.get("tokens_in", 0), r.get("tokens_out", 0)
        if r.get("llm_failed"):
            run.status = "degraded"
        return {"run_id": run.id, "read_by": r["read_by"], "fields": r["fields"], "items": r["items"],
                "checks": r["checks"], "verdict": r["verdict"], "llm_used": run.llm_used, "notes": notes}


@router.post("/submit")
def submit(body: SubmitBody, request: Request) -> dict:
    """Re-check the (possibly edited) record on the server, and queue it only if nothing fails."""
    state = request.app.state
    fields = {f: body.fields.get(f) for f in FIELDS}
    name = (fields.get("business_name") or "").strip()
    with track_run(state.settings.database_path, "onboarding-agent", f"submit | {name[:60]}") as run:
        checks = state.onboarding_agent.recheck(fields, body.items)
        if verdict(checks) != "ready":
            run.outcome = "blocked"
            return {"status": "blocked", "checks": checks,
                    "message": "Not queued: fix the failed checks first."}
        draft_id = "NEW-" + uuid.uuid4().hex[:6].upper()
        db.insert_onboarding(state.settings.database_path, {
            "id": draft_id, "submitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "business_name": name, "city": fields.get("city"), "category": fields.get("category"),
            "record": json.dumps({"fields": fields, "items": body.items}, ensure_ascii=False),
        })
        run.outcome = "queued"
        return {"status": "queued", "draft_id": draft_id, "checks": checks,
                "message": f"{name} is queued for account setup as {draft_id}. This demo does not create real accounts."}


@router.get("/queue")
def queue(request: Request) -> list[dict]:
    rows = db.list_onboarding(request.app.state.settings.database_path)
    return [{**r, "record": json.loads(r["record"])} for r in rows]
