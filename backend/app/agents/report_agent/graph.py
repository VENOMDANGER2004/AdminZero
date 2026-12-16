"""Report Agent as a LangGraph state graph.

    START -> saved report picked? ------------------------------> run_saved -> END
          -> LLM on? -> write_sql -> run_sql -> summarize -> END
                           ^           |  (query refused or failed: one retry with the error)
                           +-----------+
                         LLM off, LLM error, or query failed twice
          -> match_saved -> run_saved -> END          (or no_match -> END)

write_sql asks the model for one SQLite query. run_sql sends it through the guard in data.py:
read-only database, SELECT only, two tables, a function allowlist, a time limit and a row cap.
If the query is refused or fails, the error goes back to the model once. Saved reports are the
fallback: with no key, a rate limit or a model failure, the agent still answers the common questions.
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...llm import LLMClient, LLMError
from .data import QueryError, ReportStore
from .prompts import SUMMARY_SYSTEM_PROMPT, build_sql_prompt, build_summary_prompt, sql_system_prompt
from .reports import REPORTS_BY_ID, SAVED_REPORTS, Params, extract_params, match_report, period_note

MAX_SQL_ATTEMPTS = 2


class ReportState(TypedDict, total=False):
    question: str | None
    report_id: str | None
    closest_match: bool
    allow_llm: bool
    source: str
    title: str
    summary: str
    period: str | None
    sql: str | None
    sql_attempts: int
    last_error: str | None
    next: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    chart: dict[str, str] | None
    notes: list[str]
    suggestions: list[dict[str, str]]
    llm_used: bool
    llm_failed: bool
    tokens_in: int
    tokens_out: int


def suggestions() -> list[dict[str, str]]:
    return [{"id": r.id, "title": r.title, "example": r.example} for r in SAVED_REPORTS]


def suggest_chart(columns: list[str], rows: list[list[Any]]) -> dict[str, str] | None:
    """A bar chart fits when the first column is a text label and another column is numeric."""
    if len(columns) < 2 or not 2 <= len(rows) <= 40:
        return None
    if not all(isinstance(r[0], str) for r in rows):
        return None
    numeric = [
        i for i in range(1, len(columns))
        if all(r[i] is None or isinstance(r[i], (int, float)) for r in rows) and any(r[i] is not None for r in rows)
    ]
    if not numeric:
        return None
    preferred = next((i for i in numeric if "gmv" in columns[i].lower() or "revenue" in columns[i].lower()), numeric[0])
    return {"label": columns[0], "value": columns[preferred]}


class ReportAgent:
    name = "report-agent"

    def __init__(self, llm: LLMClient, store: ReportStore) -> None:
        self.llm = llm
        self.store = store
        self.graph = self._build()

    # ----------------------------------------------------------------- routing
    def _route_start(self, state: ReportState) -> str:
        if state.get("report_id"):
            return "run_saved"
        if state.get("allow_llm") and self.llm.enabled:
            return "write_sql"
        return "match_saved"

    @staticmethod
    def _route_next(state: ReportState) -> str:
        return state["next"]

    # ----------------------------------------------------------------- nodes
    def _match_saved(self, state: ReportState) -> dict[str, Any]:
        report, _score = match_report(state.get("question") or "")
        if report:
            return {"report_id": report.id, "closest_match": True, "next": "run_saved"}
        return {
            "source": "no_match", "title": "No matching report",
            "summary": "No saved report matches this question. Pick one of the saved reports, "
                       "or rephrase the question.",
            "suggestions": suggestions(), "next": "end",
        }

    def _run_saved(self, state: ReportState) -> dict[str, Any]:
        notes = list(state.get("notes", []))
        report = REPORTS_BY_ID.get(state.get("report_id") or "")
        if report is None:
            return {"source": "no_match", "title": "Unknown report", "summary": "There is no saved report with that id.",
                    "suggestions": suggestions(), "notes": notes}
        if state.get("closest_match"):
            notes.append(f'Closest saved report: "{report.title}". It may not answer your exact question.')
        info = self.store.info
        if state.get("question"):
            params, extra = extract_params(state["question"], report, info)
            notes += extra
        else:
            params = Params(days=report.default_days, limit=report.extra.get("limit", 10))
        result = self.store.query(report.sql, params.bind(info))
        chart = report.chart if report.chart and len(result.rows) >= 2 else None
        title = report.title
        filters = [f for f in (params.category, params.city) if f]
        if filters:
            title += f" ({', '.join(filters)})"
        return {
            "source": "saved_report", "title": title, "summary": report.headline(result, params, info),
            "period": period_note(params, report, info), "sql": report.sql.strip(),
            "columns": result.columns, "rows": result.rows, "truncated": result.truncated,
            "chart": chart, "notes": notes,
        }

    def _write_sql(self, state: ReportState) -> dict[str, Any]:
        notes = list(state.get("notes", []))
        tokens_in, tokens_out = state.get("tokens_in", 0), state.get("tokens_out", 0)
        try:
            resp = self.llm.chat_json(
                sql_system_prompt(self.store.schema_text(), self.store.info),
                build_sql_prompt(state["question"] or "", state.get("sql"), state.get("last_error")),
                temperature=0.0,
            )
        except LLMError as exc:
            notes.append(f"The LLM could not write a query ({exc}).")
            return {"notes": notes, "llm_failed": True, "next": "match_saved"}

        tokens_in, tokens_out = tokens_in + resp.tokens_in, tokens_out + resp.tokens_out
        sql = resp.data.get("sql")
        update = {"llm_used": True, "tokens_in": tokens_in, "tokens_out": tokens_out,
                  "sql_attempts": state.get("sql_attempts", 0) + 1}
        if not isinstance(sql, str) or not sql.strip():
            reason = str(resp.data.get("explanation") or "it did not return a query")
            notes.append(f"The LLM did not write a query: {reason}")
            return {**update, "notes": notes, "next": "match_saved"}
        title = str(resp.data.get("title") or "Report").strip()[:120]
        return {**update, "sql": sql.strip(), "title": title, "next": "run_sql"}

    def _run_sql(self, state: ReportState) -> dict[str, Any]:
        try:
            result = self.store.query(state["sql"] or "")
        except QueryError as exc:
            notes = list(state.get("notes", []))
            if state.get("sql_attempts", 0) < MAX_SQL_ATTEMPTS:
                notes.append(f"The first query was refused or failed ({exc}), so the LLM was asked to fix it.")
                return {"last_error": str(exc), "notes": notes, "next": "write_sql"}
            notes.append(f"The LLM's query failed twice ({exc}).")
            return {"last_error": str(exc), "notes": notes, "llm_failed": True, "sql": None, "next": "match_saved"}
        return {"columns": result.columns, "rows": result.rows, "truncated": result.truncated,
                "source": "llm_sql", "next": "summarize"}

    def _summarize(self, state: ReportState) -> dict[str, Any]:
        rows, columns = state.get("rows", []), state.get("columns", [])
        chart = suggest_chart(columns, rows)
        if not rows:
            return {"summary": "The query ran but no rows matched.", "chart": None}
        try:
            resp = self.llm.chat_json(
                SUMMARY_SYSTEM_PROMPT,
                build_summary_prompt(state["question"] or "", columns, rows, len(rows), state.get("truncated", False)),
            )
            summary = str(resp.data.get("summary") or "").strip()
            if not summary:
                raise LLMError("empty summary")
            return {"summary": summary, "chart": chart,
                    "tokens_in": state.get("tokens_in", 0) + resp.tokens_in,
                    "tokens_out": state.get("tokens_out", 0) + resp.tokens_out}
        except LLMError as exc:
            notes = list(state.get("notes", [])) + [f"The summary step failed ({exc}); showing the rows only."]
            return {"summary": f"The query returned {len(rows)} row{'s' if len(rows) != 1 else ''}.",
                    "chart": chart, "notes": notes, "llm_failed": True}

    def _build(self):
        g = StateGraph(ReportState)
        g.add_node("match_saved", self._match_saved)
        g.add_node("run_saved", self._run_saved)
        g.add_node("write_sql", self._write_sql)
        g.add_node("run_sql", self._run_sql)
        g.add_node("summarize", self._summarize)

        g.add_conditional_edges(START, self._route_start,
                                {"run_saved": "run_saved", "write_sql": "write_sql", "match_saved": "match_saved"})
        g.add_conditional_edges("match_saved", self._route_next, {"run_saved": "run_saved", "end": END})
        g.add_edge("run_saved", END)
        g.add_conditional_edges("write_sql", self._route_next, {"run_sql": "run_sql", "match_saved": "match_saved"})
        g.add_conditional_edges("run_sql", self._route_next,
                                {"summarize": "summarize", "write_sql": "write_sql", "match_saved": "match_saved"})
        g.add_edge("summarize", END)
        return g.compile()

    # ----------------------------------------------------------------- entry point
    def run(self, question: str | None = None, report_id: str | None = None, allow_llm: bool = True) -> ReportState:
        initial: ReportState = {
            "question": question, "report_id": report_id, "closest_match": False, "allow_llm": allow_llm,
            "notes": [], "suggestions": [], "llm_used": False, "llm_failed": False,
            "tokens_in": 0, "tokens_out": 0, "sql_attempts": 0, "sql": None, "last_error": None,
            "columns": [], "rows": [], "truncated": False, "chart": None, "period": None,
        }
        return self.graph.invoke(initial)
