"""Support Copilot as a LangGraph state graph.

    START -> triage -> retrieve -> (escalate only?) ----------------------------> decide -> END
                                \\-> (LLM on?) -> answer_llm ------> check_answer -/
                                              \\-> answer_extractive -/

triage applies escalation rules (legal, security, privacy, account-specific payments, fee changes).
retrieve finds the policy sections with BM25. The LLM writes the answer from those sections only;
check_answer rejects answers that cite sections it was not given or contain numbers that are not in
the cited policy, and falls back to quoting the policy. Low-scoring questions go to a person.
"""

from __future__ import annotations

import re
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .retrieval import BM25, Passage, load_passages
from .rules import MIN_SCORE, Escalation, extractive_answer, is_upset, match_escalation, ungrounded_numbers

EXAMPLES = [
    "When will I get my money from yesterday's UPI payments?",
    "How do I refund a customer who paid by card?",
    "Can I send SMS offers at 11 pm?",
    "My payout of ₹12,400 from 10 Dec has not reached my bank",
    "Someone logged into my account and changed my bank details",
    "Can you get me a business loan?",
]


class SupportState(TypedDict, total=False):
    question: str
    allow_llm: bool
    escalation: Escalation | None
    upset: bool
    hits: list[tuple[Passage, float]]
    answer: str | None
    citations: list[str]
    written_by: str | None
    decision: str
    no_policy: bool
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]


class SupportCopilot:
    name = "support-copilot"

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm
        self.passages = load_passages()
        self.index = BM25(self.passages)
        self.graph = self._build()

    # ----------------------------------------------------------------- nodes
    def _triage(self, state: SupportState) -> dict[str, Any]:
        q = state["question"]
        return {"escalation": match_escalation(q), "upset": is_upset(q)}

    def _retrieve(self, state: SupportState) -> dict[str, Any]:
        q = state["question"]
        esc = state.get("escalation")
        if esc and esc.team == "Payments Ops":
            q += " missing payout"
        hits = self.index.search(q, k=4)
        return {"hits": hits, "no_policy": not hits or hits[0][1] < MIN_SCORE}

    def _route(self, state: SupportState) -> str:
        esc = state.get("escalation")
        if (esc and not esc.also_answer) or state.get("no_policy"):
            return "decide"
        return "answer_llm" if state.get("allow_llm") and self.llm.enabled else "answer_extractive"

    def _answer_llm(self, state: SupportState) -> dict[str, Any]:
        passages = [p for p, _ in state["hits"]]
        notes = list(state.get("notes", []))
        try:
            resp = self.llm.chat_json(SYSTEM_PROMPT, build_user_prompt(state["question"], passages), 0.1)
        except LLMError as exc:
            notes.append(f"The LLM could not answer ({exc}), so the policy is quoted instead.")
            return {**self._answer_extractive(state), "notes": notes, "llm_failed": True}
        d = resp.data
        base = {"llm_used": True, "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out, "notes": notes}
        if not d.get("answerable") or not str(d.get("answer") or "").strip():
            notes.append("The LLM found no answer in the policies.")
            return {**base, "answer": None, "citations": [], "no_policy": True}
        answer = re.sub(r"\s*\[[a-z0-9-]+#[a-z0-9-]+\]", "", str(d["answer"])).strip()  # sources are shown separately
        return {**base, "answer": answer, "written_by": "llm",
                "citations": [str(c) for c in (d.get("citations") or [])]}

    def _answer_extractive(self, state: SupportState) -> dict[str, Any]:
        passages = [p for p, _ in state["hits"]]
        return {"answer": extractive_answer(passages), "citations": [passages[0].id], "written_by": "policy"}

    def _check_answer(self, state: SupportState) -> dict[str, Any]:
        if state.get("written_by") != "llm" or not state.get("answer"):
            return {}
        given = {p.id: p for p, _ in state["hits"]}
        notes = list(state.get("notes", []))
        cited = [c for c in state.get("citations", []) if c in given]
        problems = []
        if not cited:
            problems.append("it cited no policy section it was given")
        extra = ungrounded_numbers(state["answer"], [given[c] for c in cited] or list(given.values()),
                                   state["question"])
        if extra:
            problems.append(f"it used numbers not in the cited policy ({', '.join(extra)})")
        if problems:
            notes.append(f"The LLM answer was replaced with the policy text because {' and '.join(problems)}.")
            return {**self._answer_extractive(state), "notes": notes}
        return {"citations": cited}

    def _decide(self, state: SupportState) -> dict[str, Any]:
        esc = state.get("escalation")
        if state.get("answer") and not state.get("no_policy"):
            return {"decision": "answered_and_escalated" if esc else "answered"}
        return {"decision": "escalated", "answer": None}

    def _build(self):
        g = StateGraph(SupportState)
        for name, fn in [("triage", self._triage), ("retrieve", self._retrieve), ("answer_llm", self._answer_llm),
                         ("answer_extractive", self._answer_extractive), ("check_answer", self._check_answer),
                         ("decide", self._decide)]:
            g.add_node(name, fn)
        g.add_edge(START, "triage")
        g.add_edge("triage", "retrieve")
        g.add_conditional_edges("retrieve", self._route, {"decide": "decide", "answer_llm": "answer_llm",
                                                          "answer_extractive": "answer_extractive"})
        g.add_edge("answer_llm", "check_answer")
        g.add_edge("answer_extractive", "check_answer")
        g.add_edge("check_answer", "decide")
        g.add_edge("decide", END)
        return g.compile()

    def run(self, question: str, allow_llm: bool = True) -> SupportState:
        return self.graph.invoke({"question": question, "allow_llm": allow_llm, "notes": [], "citations": [],
                                  "llm_used": False, "tokens_in": 0, "tokens_out": 0, "written_by": None})

    def handoff(self, state: SupportState) -> dict | None:
        """What a person needs when the question is escalated."""
        esc = state.get("escalation")
        if state["decision"] == "answered":
            return None
        if esc:
            team, reason, priority = esc.team, esc.reason, esc.priority
        else:
            team, reason, priority = "Support", "No policy covers this question.", "normal"
        if state.get("upset"):
            priority, reason = "high", reason + " The merchant sounds upset."
        policies = [p.id for p, _ in state.get("hits", [])][:3]
        holding = ("Thanks for letting us know. I have passed this to our "
                   f"{team} team, and they will get back to you here. Please do not share passwords or OTPs.")
        return {"team": team, "priority": priority, "reason": reason, "policies_checked": policies,
                "holding_reply": holding}
