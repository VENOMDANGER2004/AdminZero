"""Input and output models for the Report Agent."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class ReportRequest(BaseModel):
    question: str | None = Field(None, max_length=500, description="A question in plain English")
    report_id: str | None = Field(None, max_length=60, description="Run this saved report instead of matching")
    use_llm: bool = True

    @model_validator(mode="after")
    def _need_one(self) -> "ReportRequest":
        if self.question is not None:
            self.question = self.question.strip() or None
        if not self.question and not self.report_id:
            raise ValueError("Ask a question or pick a saved report.")
        if self.question and len(self.question) < 3:
            raise ValueError("The question is too short.")
        return self


Source = Literal["saved_report", "llm_sql", "no_match"]


class Chart(BaseModel):
    label: str
    value: str


class ReportResult(BaseModel):
    run_id: str
    question: str | None
    source: Source
    report_id: str | None = None
    closest_match: bool = False
    title: str
    summary: str
    period: str | None = None
    sql: str | None = None
    columns: list[str] = Field(default_factory=list)
    rows: list[list[Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    chart: Chart | None = None
    data_through: str
    llm_used: bool = False
    notes: list[str] = Field(default_factory=list)
    suggestions: list[dict[str, str]] = Field(default_factory=list)
