"""API for the Workflow Miner."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..agents.workflow_miner import SAMPLE_LOG, LogError
from ..monitoring import client_ip, track_run

router = APIRouter(prefix="/api/agents/workflow-miner", tags=["Workflow Miner"])


class MineBody(BaseModel):
    csv_text: str | None = Field(None, max_length=300_000, description="Your own task log as CSV; empty = sample log")
    use_llm: bool = True


@router.get("/sample")
def sample() -> dict:
    text = SAMPLE_LOG.read_text(encoding="utf-8")
    lines = text.strip().splitlines()
    return {"rows": len(lines) - 1, "preview": "\n".join(lines[:9]), "columns": lines[0].split(",")}


@router.post("/mine")
def mine(body: MineBody, request: Request) -> dict:
    state = request.app.state
    source = "pasted log" if body.csv_text else "sample log"
    bad_input = None
    with track_run(state.settings.database_path, "workflow-miner", f"mine {source}") as run:
        notes: list[str] = []
        allow_llm = body.use_llm and state.llm.enabled
        if body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: each pattern is named after its most typical task.")
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for LLM naming, so patterns use their most typical task.")
        try:
            r = state.workflow_miner.run(body.csv_text or None, allow_llm=allow_llm)
        except LogError as exc:  # the user's CSV was unusable: log it, then answer 422 below
            run.outcome = "bad_input"
            run.add_note(str(exc))
            bad_input = str(exc)
        else:
            notes += r.get("notes", [])
            run.outcome = "mined"
            run.llm_used = r.get("llm_used", False)
            run.tokens_in, run.tokens_out = r.get("tokens_in", 0), r.get("tokens_out", 0)
            if r.get("llm_failed"):
                run.status = "degraded"
    if bad_input:
        raise HTTPException(422, bad_input)
    return {"run_id": run.id, "source": source, "summary": r["summary"], "opportunities": r["opportunities"],
            "patterns": r["patterns"], "llm_used": run.llm_used, "notes": notes}
