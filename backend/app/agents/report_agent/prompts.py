"""Prompts for the Report Agent's two LLM steps: writing SQL and summarising the result."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from .data import DataInfo

SQL_SYSTEM_PROMPT = """You write SQLite queries for a merchant-operations team in India.
You answer the team's question with ONE read-only query over the tables below.

{schema}

Rules:
- Write exactly one SQLite SELECT statement (a WITH ... SELECT is fine). Nothing else.
- Use only the tables and columns listed above. There are no other tables.
- The data ends on {end}. Treat {end} as today. Never use 'now', CURRENT_DATE or similar.
  "Last 7 days" means date BETWEEN '{last7}' AND '{end}'; "last 30 days" means date BETWEEN '{last30}' AND '{end}'.
  If no period is given, use the last 30 days for questions about sales.
- Dates are TEXT in YYYY-MM-DD, so compare them as strings and use date(), strftime() and julianday() for date math.
- Join daily_metrics to merchants on merchant_id to filter or group by category, city, plan or account manager.
- Give every computed column a short snake_case alias (gmv, orders, share_pct, change_pct...).
- ROUND money to whole rupees and percentages to 1 decimal place.
- Sort the rows in the most useful order and LIMIT long lists to 50 rows.
- If the question cannot be answered from these tables, set "sql" to null and say why in "explanation".

Reply with ONLY a JSON object:
{{"title": "short report title", "sql": "the query", "explanation": "one sentence on what the query does"}}"""


def build_sql_prompt(question: str, previous_sql: str | None = None, error: str | None = None) -> str:
    parts = [f"QUESTION: {question}"]
    if previous_sql and error:
        parts += ["", "Your previous query failed:", previous_sql, "", f"Error: {error}",
                  "", "Write a corrected query."]
    return "\n".join(parts)


def sql_system_prompt(schema: str, info: DataInfo) -> str:
    return SQL_SYSTEM_PROMPT.format(
        schema=schema,
        end=info.end.isoformat(),
        last7=(info.end - timedelta(days=6)).isoformat(),
        last30=(info.end - timedelta(days=29)).isoformat(),
    )


SUMMARY_SYSTEM_PROMPT = """You summarise query results for a merchant-operations team in India.

Write 2 to 4 plain sentences that answer the question directly, leading with the most important finding.
Hard rules:
- Use ONLY numbers that appear in the rows given to you. Do not estimate, extrapolate or invent figures.
- Only if the RESULT line says some rows are not shown, say "of the rows shown" rather than implying a total.
  When it says all rows are shown, do not say "of the rows shown".
- Write money in rupees with the ₹ sign and Indian digit grouping (₹12,34,567).
- If the result is empty, say that nothing matched.
- Do not describe the SQL.

Reply with ONLY a JSON object: {"summary": "..."}"""


def build_summary_prompt(question: str, columns: list[str], rows: list[list[Any]], row_count: int,
                         truncated: bool, max_rows: int = 30) -> str:
    shown = rows[:max_rows]
    note = f"{row_count} row{'s' if row_count != 1 else ''}"
    if truncated:
        note += "; more rows exist but were not returned"
    if len(shown) < len(rows):
        note += f"; only the first {len(shown)} are shown"
    if not truncated and len(shown) == len(rows):
        note += "; all rows are shown"
    return "\n".join([
        f"QUESTION: {question}",
        f"RESULT: {note}",
        f"COLUMNS: {json.dumps(columns)}",
        "ROWS:",
        *[json.dumps(r, ensure_ascii=False, default=str) for r in shown],
    ])
