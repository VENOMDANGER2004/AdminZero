"""Campaign QC Agent as a LangGraph state graph.

    START -> run_checks -> (LLM on?) -> llm_review -> score -> END
                                  \\-------------------/

run_checks calls every rule tool. llm_review asks the model for a language review
and corrected copy, grounded in the offer settings and the rule results. If the
LLM is off, rate-limited or fails, the agent still returns the rule results.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from ...llm import LLMClient, LLMError
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rules import run_all_checks, score_checks
from .schemas import CampaignInput, CheckResult, LLMReview


class QCState(TypedDict, total=False):
    campaign: CampaignInput
    today: date
    allow_llm: bool
    checks: list[CheckResult]
    llm_review: LLMReview | None
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]
    verdict: str
    score: int
    counts: dict[str, int]


class CampaignQCAgent:
    name = "campaign-qc"

    def __init__(self, llm: LLMClient, live_check: Callable[[str], str | None] | None = None) -> None:
        self.llm = llm
        self.live_check = live_check
        self.graph = self._build()

    # ----------------------------------------------------------------- nodes
    def _run_checks(self, state: QCState) -> dict[str, Any]:
        checks = run_all_checks(state["campaign"], state["today"], self.live_check)
        return {"checks": checks}

    def _route(self, state: QCState) -> str:
        return "llm_review" if state.get("allow_llm") and self.llm.enabled else "score"

    def _llm_review(self, state: QCState) -> dict[str, Any]:
        notes = list(state.get("notes", []))
        try:
            resp = self.llm.chat_json(SYSTEM_PROMPT, build_user_prompt(state["campaign"], state["checks"]))
            data = resp.data
            data["issues"] = [str(i) for i in (data.get("issues") or [])][:5]
            review = LLMReview.model_validate(data)
            return {"llm_review": review, "llm_used": True, "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out}
        except (LLMError, ValidationError) as exc:
            notes.append(f"Language review skipped: {exc if isinstance(exc, LLMError) else 'unexpected model output'}.")
            return {"llm_review": None, "llm_used": False, "notes": notes, "llm_failed": True}

    def _score(self, state: QCState) -> dict[str, Any]:
        verdict, score, counts = score_checks(state["checks"])
        return {"verdict": verdict, "score": score, "counts": counts}

    def _build(self):
        g = StateGraph(QCState)
        g.add_node("run_checks", self._run_checks)
        g.add_node("llm_review", self._llm_review)
        g.add_node("score", self._score)
        g.add_edge(START, "run_checks")
        g.add_conditional_edges("run_checks", self._route, {"llm_review": "llm_review", "score": "score"})
        g.add_edge("llm_review", "score")
        g.add_edge("score", END)
        return g.compile()

    # ----------------------------------------------------------------- entry point
    def run(self, campaign: CampaignInput, today: date | None = None, allow_llm: bool = True) -> QCState:
        initial: QCState = {
            "campaign": campaign,
            "today": today or date.today(),
            "allow_llm": allow_llm and campaign.run_llm_review,
            "notes": [],
            "llm_used": False,
            "tokens_in": 0,
            "tokens_out": 0,
            "llm_review": None,
        }
        return self.graph.invoke(initial)
