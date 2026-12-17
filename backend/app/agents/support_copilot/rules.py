"""Rule tools for the Support Copilot: when to hand a question to a person, and answer checks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .retrieval import Passage

MIN_SCORE = 3.0  # below this BM25 score, no policy really covers the question


@dataclass(frozen=True)
class Escalation:
    team: str
    reason: str
    priority: str  # high | normal
    also_answer: bool  # True: answer the policy part, and a person checks the account


ESCALATION_RULES: list[tuple[re.Pattern, Escalation]] = [
    (re.compile(r"\b(lawyer|legal notice|court|police|fir|consumer forum|sue)\b", re.I),
     Escalation("Legal", "Mentions legal action.", "high", False)),
    (re.compile(r"\b(fraud|hack(ed)?|unauthori[sz]ed|scam|stolen|phishing|compromised|"
                r"someone (else )?(logged|changed|accessed|added|removed|withdrew|took|used)|"
                r"(i|we) (did not|didn't|never) (make|made|authori[sz]ed?|request(ed)?|approved?)|"
                r"without my (permission|consent|knowledge)|(wasn't|was not) me)\b", re.I),
     Escalation("Risk & Security", "Possible unauthorised access or fraud.", "high", False)),
    (re.compile(r"\b(delete (all )?my data|data deletion|erase my data|personal data|dpdp|gdpr|close my account)\b", re.I),
     Escalation("Privacy", "Account closure or data deletion request.", "normal", False)),
    (re.compile(r"(\butr\b|transaction id|not (been )?(received|credited|reached)|has not reached|hasn't reached|"
                r"missing (payout|payment)|still waiting|my payout of|my payment of|my refund of)", re.I),
     Escalation("Payments Ops", "About a specific payout or payment; someone must check the account.", "normal", True)),
    (re.compile(r"\b(waive|waiver|reduce (the|my) fee|custom pricing|discount on (the )?fee)\b", re.I),
     Escalation("Account Manager", "Asks for a fee change, which support cannot approve.", "normal", True)),
]

_ANGRY = re.compile(r"\b(worst|cheat(ed|ing)?|pathetic|useless|fed up|disgusting|ridiculous)\b|!!+", re.I)


def match_escalation(question: str) -> Escalation | None:
    for pattern, esc in ESCALATION_RULES:
        if pattern.search(question):
            return esc
    return None


def is_upset(question: str) -> bool:
    caps = [w for w in re.findall(r"[A-Za-z]{4,}", question) if w.isupper()]
    return bool(_ANGRY.search(question)) or len(caps) >= 3


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def ungrounded_numbers(answer: str, passages: list[Passage], question: str = "") -> list[str]:
    """Numbers in the answer that appear in neither the passages nor the question (a sign of a made-up fact)."""
    source = (" ".join(p.text for p in passages) + " " + question).replace(",", "")
    nums = {n.replace(",", "").rstrip(".") for n in _NUMBER.findall(answer)}
    return sorted(n for n in nums if n and not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", source))


def extractive_answer(passages: list[Passage]) -> str:
    """Rules-only answer: the most relevant policy section, quoted."""
    p = passages[0]
    return f"From our policy, \"{p.section}\": {p.text}"
