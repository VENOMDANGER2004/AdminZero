"""API for the Report Agent."""

from __future__ import annotations

from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from ..agents.report_agent import ReportRequest, ReportResult
from ..agents.report_agent.data import MAX_ROWS
from ..agents.report_agent.reports import SAVED_REPORTS
from ..agents.report_agent.weekly import build_weekly_report
from ..monitoring import track_run

router = APIRouter(prefix="/api/agents/report-agent", tags=["Report Agent"])


@router.get("/catalog")
def catalog(request: Request) -> dict:
    """What the agent can report on: the data range, the tables and the saved reports."""
    store = request.app.state.report_store
    i = store.info
    return {
        "data_from": i.start.isoformat(),
        "data_through": i.end.isoformat(),
        "merchants": i.merchants,
        "metric_rows": i.metric_rows,
        "max_rows": MAX_ROWS,
        "schema": store.schema_text(),
        "saved_reports": [
            {"id": r.id, "title": r.title, "description": r.description, "example": r.example}
            for r in SAVED_REPORTS
        ],
    }


@router.post("/ask", response_model=ReportResult)
def ask(body: ReportRequest, request: Request) -> ReportResult:
    state = request.app.state
    settings = state.settings
    summary = body.question or f"saved report: {body.report_id}"

    with track_run(settings.database_path, "report-agent", summary) as run:
        notes: list[str] = []
        allow_llm = bool(body.question) and body.use_llm and state.llm.enabled
        if body.question and body.use_llm and not state.llm.enabled and not body.report_id:
            notes.append("Rules-only mode: questions are matched to saved reports. "
                         "Add LLM_API_KEY to the backend .env to ask anything.")
        if allow_llm and not body.report_id:
            client_ip = request.client.host if request.client else "unknown"
            if not state.rate_limiter.allow(client_ip):
                allow_llm = False
                notes.append("Demo limit reached for LLM questions, so the question was matched to a saved "
                             "report instead. Try again later.")

        result = state.report_agent.run(body.question, body.report_id, allow_llm=allow_llm)
        notes += result.get("notes", [])

        run.outcome = result["source"]
        run.llm_used = result.get("llm_used", False)
        run.tokens_in = result.get("tokens_in", 0)
        run.tokens_out = result.get("tokens_out", 0)
        if result.get("llm_failed"):
            run.status = "degraded"
            run.add_note("LLM step failed or its query was refused; fell back")

        rows = result.get("rows", [])
        return ReportResult(
            run_id=run.id,
            question=body.question,
            source=result["source"],
            report_id=result.get("report_id") if result["source"] == "saved_report" else None,
            closest_match=result["source"] == "saved_report" and result.get("closest_match", False),
            title=result.get("title", "Report"),
            summary=result.get("summary", ""),
            period=result.get("period"),
            sql=result.get("sql"),
            columns=result.get("columns", []),
            rows=rows,
            row_count=len(rows),
            truncated=result.get("truncated", False),
            chart=result.get("chart"),
            data_through=state.report_store.info.end.isoformat(),
            llm_used=run.llm_used,
            notes=notes,
            suggestions=result.get("suggestions", []),
        )


def _weekly(request: Request) -> dict:
    state = request.app.state
    with track_run(state.settings.database_path, "report-agent", "weekly merchant report") as run:
        report = build_weekly_report(state.report_store)
        run.outcome = "weekly_report"
    return report


@router.get("/weekly")
def weekly(request: Request) -> dict:
    """The weekly merchant report as JSON: subject, plain text, HTML and the data for each section.

    Point a scheduler (n8n, cron) at this and email `subject` with `html` as the body.
    """
    return _weekly(request)


@router.get("/weekly.html", response_class=HTMLResponse)
def weekly_html(request: Request) -> HTMLResponse:
    """The weekly merchant report as an HTML page, to preview the email in a browser."""
    report = _weekly(request)
    return HTMLResponse(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{escape(report['subject'])}</title>"
                        f"</head><body style='margin:24px'>{report['html']}</body></html>")
