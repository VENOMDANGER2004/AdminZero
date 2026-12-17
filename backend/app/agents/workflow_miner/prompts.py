"""Prompt for naming the task patterns the Workflow Miner found."""

from __future__ import annotations

import json

SYSTEM_PROMPT = """You name groups of repeated tasks from an operations team's task log.
For each group you get an id, its most common words and a few example tasks.
Give each group a short, plain name (2 to 6 words, starting with a verb, like "Answering payout questions")
and one sentence saying what the work is. Do not mention numbers, hours or automation.

Reply with ONLY a JSON object: {"patterns": [{"id": 0, "name": "...", "description": "..."}]}"""


def build_user_prompt(patterns: list[dict]) -> str:
    return "GROUPS:\n" + "\n".join(
        json.dumps({"id": p["id"], "common_words": p["top_terms"], "examples": p["examples"]}, ensure_ascii=False)
        for p in patterns
    )
