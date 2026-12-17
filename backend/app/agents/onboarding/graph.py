"""Onboarding Document Agent as a LangGraph state graph.

    START -> (image + LLM?) -> read_image ---\\
          -> (text + LLM?)  -> read_text_llm -+-> validate -> END
          -> (text only)    -> read_text_rules/

The LLM only copies what the document says. validate is plain code: GSTIN format, state and checksum,
mobile number, PIN code against the city, FSSAI for food businesses, prices and duplicate merchants.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from .prompts import EXTRACT_PROMPT
from .rules import FIELDS, read_text, validate, verdict

SAMPLE_DIR = Path(__file__).resolve().parents[3] / "data" / "onboarding_samples"
SAMPLES = {
    "clean_form": ("Clean signup form", "A restaurant in Pune with every detail correct."),
    "form_with_mistakes": ("Form with mistakes", "Short phone number, Gujarat PIN and GSTIN for a Mumbai cafe, missing price."),
    "duplicate_merchant": ("Merchant we already have", "A signup for Peak Cafe in Mumbai, which is already a merchant."),
}


def sample_image_url(sample_id: str) -> str:
    data = (SAMPLE_DIR / f"{sample_id}.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode()


def sample_text(sample_id: str) -> str:
    return (SAMPLE_DIR / f"{sample_id}.txt").read_text(encoding="utf-8")


class OnboardState(TypedDict, total=False):
    image: str | None
    text: str | None
    allow_llm: bool
    fields: dict
    items: list[dict]
    read_by: str
    checks: list[dict]
    verdict: str
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]


def _clean_items(raw: Any) -> list[dict]:
    items = []
    for it in raw if isinstance(raw, list) else []:
        if not isinstance(it, dict) or not str(it.get("name") or "").strip():
            continue
        price = it.get("price")
        try:
            price = float(str(price).replace(",", "").replace("₹", "").strip()) if price not in (None, "") else None
        except ValueError:
            price = None
        items.append({"name": str(it["name"]).strip()[:80], "price": price})
    return items[:100]


class OnboardingAgent:
    name = "onboarding-agent"

    def __init__(self, llm: LLMClient, merchants: list[dict]) -> None:
        self.llm = llm
        self.merchants = merchants
        self.graph = self._build()

    def _route(self, state: OnboardState) -> str:
        llm_on = state.get("allow_llm") and self.llm.enabled
        if state.get("image") and llm_on:
            return "read_image"
        if state.get("text") and llm_on:
            return "read_text_llm"
        return "read_text_rules"

    def _from_llm(self, state: OnboardState, images: list[str] | None, user: str, source: str) -> dict[str, Any]:
        notes = list(state.get("notes", []))
        try:
            resp = self.llm.chat_json(EXTRACT_PROMPT, user, 0.0, images=images)
        except LLMError as exc:
            if state.get("text"):
                notes.append(f"The LLM could not read the document ({exc}), so the text was read with rules.")
                return {**self._read_text_rules(state), "notes": notes, "llm_failed": True}
            notes.append(f"The LLM could not read the image ({exc}). Paste the document text to use rules instead.")
            return {"fields": {f: None for f in FIELDS}, "items": [], "read_by": "nothing", "notes": notes,
                    "llm_failed": True}
        d = resp.data
        fields = {f: (str(d[f]).strip() if d.get(f) not in (None, "") else None) for f in FIELDS}
        return {"fields": fields, "items": _clean_items(d.get("items")), "read_by": source, "llm_used": True,
                "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out, "notes": notes}

    def _read_image(self, state: OnboardState) -> dict[str, Any]:
        return self._from_llm(state, [state["image"]], "Read this merchant document.", "vision LLM")

    def _read_text_llm(self, state: OnboardState) -> dict[str, Any]:
        return self._from_llm(state, None, "DOCUMENT TEXT:\n" + state["text"], "LLM (text)")

    def _read_text_rules(self, state: OnboardState) -> dict[str, Any]:
        r = read_text(state.get("text") or "")
        return {"fields": r["fields"], "items": r["items"], "read_by": "rules (regular expressions)"}

    def _validate(self, state: OnboardState) -> dict[str, Any]:
        checks = validate(state["fields"], state["items"], self.merchants)
        if state.get("read_by") == "nothing":
            return {"checks": checks, "verdict": "needs_fixes"}
        return {"checks": checks, "verdict": verdict(checks)}

    def _build(self):
        g = StateGraph(OnboardState)
        for name, fn in [("read_image", self._read_image), ("read_text_llm", self._read_text_llm),
                         ("read_text_rules", self._read_text_rules), ("validate", self._validate)]:
            g.add_node(name, fn)
        g.add_conditional_edges(START, self._route, {"read_image": "read_image", "read_text_llm": "read_text_llm",
                                                     "read_text_rules": "read_text_rules"})
        for n in ("read_image", "read_text_llm", "read_text_rules"):
            g.add_edge(n, "validate")
        g.add_edge("validate", END)
        return g.compile()

    def run(self, image: str | None = None, text: str | None = None, allow_llm: bool = True) -> OnboardState:
        return self.graph.invoke({"image": image, "text": text, "allow_llm": allow_llm, "notes": [],
                                  "llm_used": False, "tokens_in": 0, "tokens_out": 0})

    def recheck(self, fields: dict, items: list[dict]) -> list[dict]:
        return validate(fields, _clean_items(items), self.merchants)
