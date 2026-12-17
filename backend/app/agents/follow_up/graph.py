"""Adoption & Follow-up Agent as a LangGraph state graph.

    START -> find_candidates -> (LLM on?) -> draft_llm ------> check_drafts -> END
                                      \\--> draft_template --/

find_candidates is a rule tool: features each plan includes that the merchant has not switched on,
skipping merchants who are still onboarding or inactive (those belong to the Win-back Agent).
draft_llm writes one message per merchant; anything it gets wrong is caught by check_drafts, and
a merchant whose LLM draft is missing gets the template draft. Nothing is sent from here: every
draft waits for a person to approve, edit or reject it (see `decide`).
"""

from __future__ import annotations

from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from ..merchant_data import MerchantData, fix_greeting
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rules import (
    FEATURE_INFO,
    PLAN_FEATURES,
    Candidate,
    check_draft,
    fill_name,
    find_candidates,
    template_draft,
    verdict,
)


class FollowUpState(TypedDict, total=False):
    filters: dict[str, Any]
    channel: str
    limit: int
    allow_llm: bool
    as_of: date
    candidates: list[Candidate]
    selection: Any
    raw_drafts: dict[str, dict]
    drafts: list[dict]
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]


class FollowUpAgent:
    name = "follow-up-agent"

    def __init__(self, llm: LLMClient, data: MerchantData) -> None:
        self.llm = llm
        self.data = data
        self.graph = self._build()

    # ----------------------------------------------------------------- nodes
    def _find(self, state: FollowUpState) -> dict[str, Any]:
        sel = find_candidates(self.data, state["as_of"], limit=state["limit"], **state["filters"])
        return {"candidates": sel.candidates, "selection": sel}

    def _route(self, state: FollowUpState) -> str:
        if not state["candidates"]:
            return "check_drafts"
        return "draft_llm" if state.get("allow_llm") and self.llm.enabled else "draft_template"

    def _draft_llm(self, state: FollowUpState) -> dict[str, Any]:
        notes = list(state.get("notes", []))
        try:
            resp = self.llm.chat_json(SYSTEM_PROMPT, build_user_prompt(state["candidates"], state["channel"]), 0.4)
        except LLMError as exc:
            notes.append(f"The LLM could not write drafts ({exc}), so templates were used.")
            return {**self._draft_template(state), "notes": notes, "llm_failed": True}
        raw: dict[str, dict] = {}
        for d in resp.data.get("drafts") or []:
            if isinstance(d, dict) and isinstance(d.get("message"), str) and d.get("merchant_id"):
                raw[str(d["merchant_id"])] = {"subject": d.get("subject"), "message": fix_greeting(d["message"]),
                                              "written_by": "llm"}
        missing = [c for c in state["candidates"] if c.merchant.merchant_id not in raw]
        for c in missing:
            subject, body = template_draft(c, state["channel"])
            raw[c.merchant.merchant_id] = {"subject": subject, "message": body, "written_by": "template"}
        if missing:
            notes.append(f"The LLM skipped {len(missing)} merchant(s); they got the template draft.")
        return {"raw_drafts": raw, "llm_used": True, "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out,
                "notes": notes}

    def _draft_template(self, state: FollowUpState) -> dict[str, Any]:
        raw = {}
        for c in state["candidates"]:
            subject, body = template_draft(c, state["channel"])
            raw[c.merchant.merchant_id] = {"subject": subject, "message": body, "written_by": "template"}
        return {"raw_drafts": raw}

    def _check(self, state: FollowUpState) -> dict[str, Any]:
        drafts = []
        channel = state["channel"]
        for c in state["candidates"]:
            raw = state.get("raw_drafts", {}).get(c.merchant.merchant_id)
            if not raw:
                continue
            subject = raw["subject"] if channel == "email" else None
            checks = check_draft(raw["message"], subject, channel, c.feature, c.merchant)
            drafts.append({
                **c.to_dict(),
                "feature": c.feature,
                "feature_label": FEATURE_INFO[c.feature]["label"],
                "channel": channel,
                "subject": subject,
                "message": fill_name(raw["message"], c.merchant),
                "written_by": raw["written_by"],
                "checks": checks,
                "verdict": verdict(checks),
            })
        return {"drafts": drafts}

    def _build(self):
        g = StateGraph(FollowUpState)
        g.add_node("find_candidates", self._find)
        g.add_node("draft_llm", self._draft_llm)
        g.add_node("draft_template", self._draft_template)
        g.add_node("check_drafts", self._check)
        g.add_edge(START, "find_candidates")
        g.add_conditional_edges("find_candidates", self._route,
                                {"draft_llm": "draft_llm", "draft_template": "draft_template",
                                 "check_drafts": "check_drafts"})
        g.add_edge("draft_llm", "check_drafts")
        g.add_edge("draft_template", "check_drafts")
        g.add_edge("check_drafts", END)
        return g.compile()

    # ----------------------------------------------------------------- entry points
    def run(self, filters: dict[str, Any] | None = None, channel: str = "whatsapp", limit: int = 5,
            allow_llm: bool = True) -> FollowUpState:
        clean = {k: v for k, v in (filters or {}).items() if v}
        return self.graph.invoke({
            "filters": clean, "channel": channel, "limit": limit, "allow_llm": allow_llm,
            "as_of": self.data.end, "notes": [], "llm_used": False, "tokens_in": 0, "tokens_out": 0,
        })

    def decide(self, merchant_id: str, feature: str, channel: str, subject: str | None, message: str,
               decision: str) -> dict[str, Any]:
        """A person's decision on a draft. Approval re-checks everything; nothing is trusted from the browser."""
        m = self.data.get(merchant_id)
        if m is None:
            return {"status": "blocked", "checks": [], "detail": f"Unknown merchant {merchant_id}.", "message": message}
        if feature not in FEATURE_INFO or feature not in PLAN_FEATURES.get(m.plan, []):
            return {"status": "blocked", "checks": [], "message": message,
                    "detail": f"{m.business_name}'s {m.plan} plan does not include {feature}."}
        if m.features.get(feature):
            return {"status": "blocked", "checks": [], "message": message,
                    "detail": f"{m.business_name} already uses {FEATURE_INFO[feature]['label']}."}
        if decision == "reject":
            return {"status": "rejected", "checks": [], "message": message, "detail": "Rejected. Nothing will be sent."}
        checks = check_draft(message, subject if channel == "email" else None, channel, feature, m)
        if verdict(checks) != "ready":
            failed = "; ".join(c["detail"] for c in checks if c["status"] == "fail")
            return {"status": "blocked", "checks": checks, "message": message,
                    "detail": f"Fix these before approving: {failed}"}
        return {"status": "queued", "checks": checks, "message": message,
                "detail": f"Approved and queued for {m.business_name}. This demo does not send real messages."}
