"""Workflow Miner as a LangGraph state graph.

    START -> parse -> cluster -> match -> (LLM on?) -> name_llm ----> rank -> END
                                                  \\-> name_rules -/

cluster groups similar tasks (TF-IDF + agglomerative clustering). match uses rules to say which agent
could take over each task. rank adds up hours per week for each agent. The LLM only names the
patterns; all hours and matches come from the data and the rules.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from .prompts import SYSTEM_PROMPT, build_user_prompt
from .rules import CATEGORY_INFO, FIT_WEIGHT, Task, categorize, parse_log, weeks_covered
from .text_mining import cluster_patterns, medoid, silhouette, tfidf, tokenize, top_terms

SAMPLE_LOG = Path(__file__).resolve().parents[3] / "data" / "task_log.csv"
THRESHOLD = 0.2
MAX_NAMED = 15


class MinerState(TypedDict, total=False):
    csv_text: str
    allow_llm: bool
    tasks: list[Task]
    weeks: float
    labels: list[int]
    vectors: list[dict]
    quality: float
    categories: list[str | None]
    patterns: list[dict]
    opportunities: list[dict]
    summary: dict
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int
    notes: list[str]


class WorkflowMiner:
    name = "workflow-miner"

    def __init__(self, llm: LLMClient, merchant_names: list[str] | None = None) -> None:
        self.llm = llm
        # Merchant names are removed before clustering, so "Called Royal Cafe" and "Called Peak Gym" match.
        self.remove = sorted((n.lower() for n in merchant_names or []), key=len, reverse=True)
        self.graph = self._build()

    def _hours(self, minutes: int, weeks: float) -> float:
        return round(minutes / 60 / weeks, 1)

    # ----------------------------------------------------------------- nodes
    def _parse(self, state: MinerState) -> dict[str, Any]:
        tasks, notes = parse_log(state["csv_text"])
        return {"tasks": tasks, "weeks": weeks_covered(tasks), "notes": state.get("notes", []) + notes}

    def _cluster(self, state: MinerState) -> dict[str, Any]:
        docs = [tokenize(t.text, self.remove) for t in state["tasks"]]
        vectors, _ = tfidf(docs, min_df=2, max_df_ratio=0.3)
        labels = cluster_patterns(vectors, THRESHOLD)
        return {"vectors": vectors, "labels": labels, "quality": silhouette(vectors, labels)}

    def _match(self, state: MinerState) -> dict[str, Any]:
        tasks, labels, vectors, weeks = state["tasks"], state["labels"], state["vectors"], state["weeks"]
        cats = [categorize(t.text) for t in tasks]
        patterns = []
        for cid in sorted(set(labels)):
            idx = [i for i, l in enumerate(labels) if l == cid]
            members = [tasks[i] for i in idx]
            minutes = sum(t.minutes for t in members)
            cat, n = Counter(cats[i] for i in idx).most_common(1)[0]
            typical = members[medoid([vectors[i] for i in idx])].text
            examples = list(dict.fromkeys(t.text for t in members))[:3]
            patterns.append({
                "id": cid, "name": self._generic(typical), "description": "", "tasks": len(idx),
                "hours_per_week": self._hours(minutes, weeks), "people": len({t.person for t in members if t.person}),
                "top_terms": top_terms([vectors[i] for i in idx]), "examples": examples, "match": cat,
                "match_share": round(n / len(idx), 2),
            })
        patterns.sort(key=lambda p: -p["hours_per_week"])
        return {"categories": cats, "patterns": patterns}

    def _generic(self, text: str) -> str:
        t = text
        for name in self.remove:
            t = re.sub(re.escape(name) + r"('s)?", "<merchant>", t, flags=re.I)
        return t[:80]

    def _route(self, state: MinerState) -> str:
        return "name_llm" if state.get("allow_llm") and self.llm.enabled else "name_rules"

    def _name_llm(self, state: MinerState) -> dict[str, Any]:
        patterns = [dict(p) for p in state["patterns"]]
        notes = list(state.get("notes", []))
        top = patterns[:MAX_NAMED]
        try:
            resp = self.llm.chat_json(SYSTEM_PROMPT, build_user_prompt(top), 0.2)
        except LLMError as exc:
            notes.append(f"The LLM could not name the patterns ({exc}), so the most typical task names them.")
            return {"notes": notes, "llm_failed": True}
        by_id = {p["id"]: p for p in top}
        named = 0
        for item in resp.data.get("patterns") or []:
            try:
                p = by_id.get(int(item.get("id")))
            except (TypeError, ValueError):
                continue
            name = str(item.get("name") or "").strip()
            if p and 2 <= len(name) <= 60 and not re.search(r"\d", name):
                p["typical"] = p["name"]
                p["name"] = name
                p["description"] = str(item.get("description") or "").strip()[:200]
                named += 1
        if named < len(top):
            notes.append(f"The LLM named {named} of {len(top)} patterns; the rest use their most typical task.")
        return {"patterns": patterns, "notes": notes, "llm_used": True,
                "tokens_in": resp.tokens_in, "tokens_out": resp.tokens_out}

    def _name_rules(self, state: MinerState) -> dict[str, Any]:
        return {}

    def _rank(self, state: MinerState) -> dict[str, Any]:
        tasks, cats, weeks = state["tasks"], state["categories"], state["weeks"]
        minutes: Counter = Counter()
        count: Counter = Counter()
        for t, c in zip(tasks, cats):
            minutes[c] += t.minutes
            count[c] += 1
        total = sum(t.minutes for t in tasks)
        opps = []
        for cat, mins in minutes.items():
            label, fit, why = CATEGORY_INFO[cat]
            hours = self._hours(mins, weeks)
            pats = [p["name"] for p in state["patterns"] if p["match"] == cat][:4]
            opps.append({"category": cat or "unmatched", "label": label, "fit": fit, "why": why,
                         "is_agent": cat is not None and cat.endswith(("agent", "qc", "copilot")),
                         "hours_per_week": hours, "tasks": count[cat], "share": round(mins / total, 3),
                         "score": round(hours * FIT_WEIGHT[fit], 1), "patterns": pats})
        opps.sort(key=lambda o: (-o["score"], -o["hours_per_week"]))
        auto = sum(o["hours_per_week"] for o in opps if o["is_agent"])
        summary = {
            "tasks": len(tasks), "weeks": weeks, "hours_per_week": self._hours(total, weeks),
            "automatable_hours_per_week": round(auto, 1),
            "automatable_share": round(sum(minutes[c] for c in minutes if c and CATEGORY_INFO[c][1] == "high") / total, 3),
            "patterns": len(state["patterns"]), "silhouette": state["quality"],
            "method": f"TF-IDF + average-linkage clustering (similarity >= {THRESHOLD})",
        }
        return {"opportunities": opps, "summary": summary}

    def _build(self):
        g = StateGraph(MinerState)
        for name, fn in [("parse", self._parse), ("cluster", self._cluster), ("match", self._match),
                         ("name_llm", self._name_llm), ("name_rules", self._name_rules), ("rank", self._rank)]:
            g.add_node(name, fn)
        g.add_edge(START, "parse")
        g.add_edge("parse", "cluster")
        g.add_edge("cluster", "match")
        g.add_conditional_edges("match", self._route, {"name_llm": "name_llm", "name_rules": "name_rules"})
        g.add_edge("name_llm", "rank")
        g.add_edge("name_rules", "rank")
        g.add_edge("rank", END)
        return g.compile()

    def run(self, csv_text: str | None = None, allow_llm: bool = True) -> MinerState:
        text = csv_text if csv_text is not None else SAMPLE_LOG.read_text(encoding="utf-8")
        return self.graph.invoke({"csv_text": text, "allow_llm": allow_llm, "notes": [], "llm_used": False,
                                  "tokens_in": 0, "tokens_out": 0})
