"""API for the Support Copilot."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from ..agents.support_copilot import EXAMPLES
from ..monitoring import client_ip, track_run

router = APIRouter(prefix="/api/agents/support-copilot", tags=["Support Copilot"])


class AskBody(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    use_llm: bool = True


@router.get("/policies")
def policies(request: Request) -> dict:
    copilot = request.app.state.support_copilot
    docs: dict[str, list[dict]] = {}
    for p in copilot.passages:
        docs.setdefault(p.doc, []).append({"id": p.id, "section": p.section, "text": p.text})
    return {"examples": EXAMPLES, "documents": [{"title": t, "sections": s} for t, s in docs.items()]}


@router.post("/ask")
def ask(body: AskBody, request: Request) -> dict:
    state = request.app.state
    with track_run(state.settings.database_path, "support-copilot", body.question) as run:
        notes: list[str] = []
        allow_llm = body.use_llm and state.llm.enabled
        if body.use_llm and not state.llm.enabled:
            notes.append("Rules-only mode: answers quote the most relevant policy section.")
        if allow_llm:
            ip = client_ip(request)
            if not state.rate_limiter.allow(ip):
                allow_llm = False
                notes.append("Demo limit reached for LLM answers, so the policy is quoted instead.")
        copilot = state.support_copilot
        r = copilot.run(body.question, allow_llm=allow_llm)
        notes += r.get("notes", [])
        run.outcome = r["decision"]
        run.llm_used = r.get("llm_used", False)
        run.tokens_in, run.tokens_out = r.get("tokens_in", 0), r.get("tokens_out", 0)
        if r.get("llm_failed"):
            run.status = "degraded"
        cited = set(r.get("citations", []))
        return {
            "run_id": run.id,
            "question": body.question,
            "decision": r["decision"],
            "answer": r.get("answer"),
            "written_by": r.get("written_by"),
            "citations": [{"id": p.id, "doc": p.doc, "section": p.section, "text": p.text, "score": s,
                           "cited": p.id in cited} for p, s in r.get("hits", [])],
            "handoff": copilot.handoff(r),
            "upset": r.get("upset", False),
            "llm_used": run.llm_used,
            "notes": notes,
        }
