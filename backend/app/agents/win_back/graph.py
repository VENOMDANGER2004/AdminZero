"""Win-back Agent: scores churn risk with a logistic-regression model and plans retention actions.

    score_all (model + rule drivers)       -> the at-risk list
    plan:  START -> explain -> (LLM on?) -> plan_llm -----> check_message -> END
                                     \\--> plan_template --/

The model and the drivers are facts; the LLM only picks from the action playbook and writes the call
notes and message. Messages are checked by rules before anyone sees them.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from ..merchant_data import Merchant, MerchantData, fix_greeting
from .model import ChurnModel, features_at, train
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rules import ACTIONS, band, check_message, driver_text, pick_actions, template_plan, unused_feature_labels


class PlanState(TypedDict, total=False):
    merchant: Merchant
    allow_llm: bool
    probability: float
    drivers: list[dict]
    rule_actions: list[str]
    actions: list[str]
    talking_points: list[str]
    message: str
    written_by: str
    checks: list[dict]
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]


class WinBackAgent:
    name = "win-back-agent"

    def __init__(self, llm: LLMClient, data: MerchantData, model: ChurnModel | None = None) -> None:
        self.llm = llm
        self.data = data
        self.model = model or train(data)
        self.graph = self._build()

    # ---------------------------------------------------------------- scoring
    def score(self, m: Merchant) -> dict | None:
        x = features_at(m, self.data.end)
        if x is None:
            return None
        p = self.model.predict(x)
        drivers = self.model.explain(x)
        for d in drivers:
            d["text"] = driver_text(d["feature"], d["value"])
        return {
            **m.public(),
            "probability": round(p, 3),
            "band": band(p),
            "drivers": drivers,
            "gmv_28d": m.gmv(self.data.end, 28),
            "gmv_prev_28d": m.gmv(self.data.end - timedelta(days=28), 28),
        }

    def score_all(self) -> list[dict]:
        out = [s for m in self.data.all() if (s := self.score(m))]
        return sorted(out, key=lambda s: -s["probability"])

    # ---------------------------------------------------------------- planning nodes
    def _explain(self, state: PlanState) -> dict[str, Any]:
        s = self.score(state["merchant"])
        drivers = s["drivers"] if s else []
        return {"probability": s["probability"] if s else 0.0, "drivers": drivers,
                "rule_actions": pick_actions(drivers, state["merchant"])}

    def _route(self, state: PlanState) -> str:
        return "plan_llm" if state.get("allow_llm") and self.llm.enabled else "plan_template"

    def _plan_llm(self, state: PlanState) -> dict[str, Any]:
        m = state["merchant"]
        facts = [d["text"] for d in state["drivers"] if d["contribution"] > 0][:4]
        prompt = build_user_prompt(m.public(), facts, state["rule_actions"], unused_feature_labels(m),
                                   m.account_manager.split()[0])
        notes = list(state.get("notes", []))
        try:
            resp = self.llm.chat_json(SYSTEM_PROMPT, prompt, 0.3)
        except LLMError as exc:
            notes.append(f"The LLM could not write the plan ({exc}), so the rule-based plan was used.")
            return {**self._plan_template(state), "notes": notes, "llm_failed": True}
        data = resp.data
        actions = [a for a in (data.get("actions") or []) if a in ACTIONS][:4]
        if not actions:
            actions = state["rule_actions"]
            notes.append("The LLM picked no valid actions, so the rule-based actions were used.")
        points = [str(p) for p in (data.get("talking_points") or []) if str(p).strip()][:5]
        message = fix_greeting(str(data.get("message") or "")) if str(data.get("message") or "").strip() else ""
        if not message:
            _, message = template_plan(m, state["drivers"], actions)
            notes.append("The LLM wrote no message, so the template was used.")
        return {"actions": actions, "talking_points": points or template_plan(m, state["drivers"], actions)[0],
                "message": message, "written_by": "llm", "llm_used": True,
                "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out, "notes": notes}

    def _plan_template(self, state: PlanState) -> dict[str, Any]:
        points, message = template_plan(state["merchant"], state["drivers"], state["rule_actions"])
        return {"actions": state["rule_actions"], "talking_points": points, "message": message,
                "written_by": "template"}

    def _check(self, state: PlanState) -> dict[str, Any]:
        m = state["merchant"]
        checks = check_message(state["message"], m)
        return {"checks": checks, "message": state["message"].replace("{first_name}", m.first_name)}

    def _build(self):
        g = StateGraph(PlanState)
        g.add_node("explain", self._explain)
        g.add_node("plan_llm", self._plan_llm)
        g.add_node("plan_template", self._plan_template)
        g.add_node("check_message", self._check)
        g.add_edge(START, "explain")
        g.add_conditional_edges("explain", self._route, {"plan_llm": "plan_llm", "plan_template": "plan_template"})
        g.add_edge("plan_llm", "check_message")
        g.add_edge("plan_template", "check_message")
        g.add_edge("check_message", END)
        return g.compile()

    def plan(self, merchant_id: str, allow_llm: bool = True) -> PlanState | None:
        m = self.data.get(merchant_id)
        if m is None:
            return None
        return self.graph.invoke({"merchant": m, "allow_llm": allow_llm, "notes": [], "llm_used": False,
                                  "tokens_in": 0, "tokens_out": 0})
