"""Rule tools for the Workflow Miner: read a task log, and match each task to an agent that could do it."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date

MAX_ROWS = 1500
DEFAULT_MINUTES = 15


@dataclass
class Task:
    text: str
    minutes: int
    day: date | None
    person: str


class LogError(ValueError):
    pass


def parse_log(text: str) -> tuple[list[Task], list[str]]:
    """Parse CSV text with a `task` column and optional `minutes`, `date` and `person` columns."""
    notes: list[str] = []
    reader = csv.DictReader(io.StringIO(text.strip()))
    fields = {f.strip().lower(): f for f in (reader.fieldnames or [])}
    task_col = next((fields[k] for k in ("task", "description", "activity", "what") if k in fields), None)
    if task_col is None:
        raise LogError("The CSV needs a column named 'task' (or 'description' or 'activity').")
    min_col = next((fields[k] for k in ("minutes", "mins", "duration", "time_spent") if k in fields), None)
    date_col = fields.get("date")
    person_col = fields.get("person") or fields.get("name") or fields.get("owner")
    tasks, bad_minutes = [], 0
    for row in reader:
        t = (row.get(task_col) or "").strip()
        if not t:
            continue
        minutes = DEFAULT_MINUTES
        if min_col:
            try:
                minutes = max(1, min(480, int(float(row.get(min_col) or ""))))
            except ValueError:
                bad_minutes += 1
        day = None
        if date_col:
            try:
                day = date.fromisoformat((row.get(date_col) or "").strip()[:10])
            except ValueError:
                day = None
        tasks.append(Task(t[:200], minutes, day, (row.get(person_col) or "").strip() if person_col else ""))
        if len(tasks) >= MAX_ROWS:
            notes.append(f"Only the first {MAX_ROWS} tasks were read.")
            break
    if len(tasks) < 10:
        raise LogError("The log needs at least 10 tasks to find patterns.")
    if not min_col:
        notes.append(f"No 'minutes' column, so every task counts as {DEFAULT_MINUTES} minutes.")
    elif bad_minutes:
        notes.append(f"{bad_minutes} rows had no valid minutes and count as {DEFAULT_MINUTES} minutes.")
    return tasks, notes


def weeks_covered(tasks: list[Task]) -> float:
    """Number of calendar weeks the log covers (a log of four Monday-to-Friday weeks is 4 weeks)."""
    weeks = {t.day.isocalendar()[:2] for t in tasks if t.day}
    return float(max(1, len(weeks)))


# Which agent could take over a task. Checked in order; the first match wins.
CATEGORIES = [
    ("keep_human", re.compile(r"\b(standup|team meeting|1:1|training|qbr|quarterly business review|growth targets|"
                              r"negotiat\w*|escalation call|with finance|interview)\b", re.I)),
    ("win-back-agent", re.compile(r"(orders dropped|drop in (sales|orders)|falling orders|gmv fell|no orders|"
                                  r"inactive merchants|churn)", re.I)),
    ("follow-up-agent", re.compile(r"(follow(ed)?[ -]up|feature|adoption|not activated|switch on|setting up loyalty|"
                                   r"loyalty setup|unused)", re.I)),
    ("onboarding-agent", re.compile(r"(menu|price list|items and prices|data entry|onboarding form|keyed in|gstin|"
                                    r"catalogue|kyc document)", re.I)),
    ("campaign-qc", re.compile(r"(campaign|promo|proofread|discount|offer copy|opt out)", re.I)),
    ("report-agent", re.compile(r"(report|gmv|pivot|excel|export(ed)?|sheet|numbers for)", re.I)),
    ("support-copilot", re.compile(r"(answer(ed)?|replied|explain(ed)?|query|question|asking why|refund timeline)", re.I)),
    ("self_serve", re.compile(r"\b(crm|phone number|contact person|address)\b", re.I)),
]

CATEGORY_INFO = {
    "campaign-qc": ("Campaign QC Agent", "high", "Checking campaign copy against rules is what this agent does."),
    "report-agent": ("Report Agent", "high", "Pulling numbers and building reports from the data."),
    "follow-up-agent": ("Adoption & Follow-up Agent", "high", "Finding merchants with unused features and drafting the nudge."),
    "win-back-agent": ("Win-back Agent", "high", "Spotting declining merchants and planning the call."),
    "onboarding-agent": ("Onboarding Document Agent", "high", "Reading menus and documents instead of typing them in."),
    "support-copilot": ("Support Copilot", "high", "Answering policy questions with citations."),
    "self_serve": ("Self-serve form", "medium", "Let merchants update their own details; no AI needed."),
    "keep_human": ("Keep with people", "low", "Meetings, negotiation and relationships need people."),
    None: ("Not matched", "unknown", "No rule matched. Read the examples and decide."),
}

FIT_WEIGHT = {"high": 1.0, "medium": 0.6, "unknown": 0.3, "low": 0.0}


def categorize(text: str) -> str | None:
    for cat, pattern in CATEGORIES:
        if pattern.search(text):
            return cat
    return None
