"""Retrieval for the Support Copilot: policy documents split by section, searched with BM25.

BM25 is a classic keyword-ranking formula. It needs no API calls or vector database, works the same
in rules-only mode, and is easy to test. A small synonym list maps the words merchants use
("money", "settlement", "dispute") onto the words in the policies ("payout", "chargeback").
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

POLICY_DIR = Path(__file__).parent / "policies"

STOPWORDS = set("""a an and are as at be been but by can could do does did for from has have how i if in into is it
its me my of on or our so than that the their them then there these they this to was we were what when where
which who why will with would you your am im i'm get got please hi hello yes no not any all just also about
only after before out up long take takes taking much many need needs should want know tell
something does whats whats""".split())

# Words merchants use -> the word the policies use.
SYNONYMS = {
    "money": "payout", "payment": "payout", "payments": "payout", "settlement": "payout", "settle": "payout",
    "settled": "payout", "transfer": "payout", "credited": "payout", "credit": "payout", "paid": "payout",
    "return": "refund", "refunds": "refund", "refunded": "refund", "moneyback": "refund",
    "dispute": "chargeback", "disputes": "chargeback", "disputed": "chargeback",
    "charge": "fee", "charges": "fee", "commission": "fee", "pricing": "fee", "price": "fee", "cost": "fee",
    "fees": "fee", "subscription": "plan", "upgrade": "plan", "downgrade": "plan",
    "verification": "kyc", "documents": "document", "pan": "kyc", "proof": "document",
    "text": "sms", "message": "sms", "messages": "sms", "night": "pm", "evening": "pm",
    "points": "loyalty", "rewards": "loyalty", "reward": "loyalty",
    "shop": "store", "website": "store", "domain": "domain", "cod": "cash",
    "hacked": "security", "login": "security", "otp": "security", "password": "security",
    "delete": "deletion", "erase": "deletion", "remove": "deletion",
    "bank": "bank", "account": "account", "holiday": "holiday", "sunday": "holiday",
    "reach": "arrive", "reached": "arrive", "receive": "arrive", "received": "arrive", "arrived": "arrive",
    "arrives": "arrive", "late": "missing", "delayed": "missing", "stuck": "hold", "paused": "hold",
}

_TOKEN = re.compile(r"[a-z0-9₹]+")


def stem(word: str) -> str:
    for suf in ("ing", "ies", "ed", "es", "s"):
        if len(word) > 4 and word.endswith(suf):
            return word[: -len(suf)] + ("y" if suf == "ies" else "")
    return word


def tokenize(text: str) -> list[str]:
    out = []
    for w in _TOKEN.findall(text.lower()):
        if w in STOPWORDS or len(w) < 2:
            continue
        w = SYNONYMS.get(w, w)
        out.append(stem(w))
    return out


@dataclass
class Passage:
    id: str  # e.g. payouts#when-payouts-arrive
    doc: str  # document title
    section: str  # section heading
    text: str
    tokens: list[str]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_passages(policy_dir: Path = POLICY_DIR) -> list[Passage]:
    passages = []
    for path in sorted(policy_dir.glob("*.md")):
        title, section, lines = path.stem, None, []

        def flush():
            if section and lines:
                body = " ".join(" ".join(lines).split())
                passages.append(Passage(f"{path.stem}#{_slug(section)}", title, section, body,
                                        tokenize(f"{section} {section} {body}")))

        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                flush()
                section, lines = line[3:].strip(), []
            elif line.strip():
                lines.append(line.strip())
        flush()
    return passages


class BM25:
    def __init__(self, passages: list[Passage], k1: float = 1.4, b: float = 0.75) -> None:
        self.passages = passages
        self.k1, self.b = k1, b
        self.tf = [Counter(p.tokens) for p in passages]
        self.lengths = [len(p.tokens) for p in passages]
        self.avg_len = sum(self.lengths) / len(self.lengths)
        df = Counter(t for p in passages for t in set(p.tokens))
        n = len(passages)
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def search(self, query: str, k: int = 4) -> list[tuple[Passage, float]]:
        q = set(tokenize(query))
        scores = []
        for i, p in enumerate(self.passages):
            s = 0.0
            for t in q:
                f = self.tf[i].get(t, 0)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg_len))
            if s > 0:
                scores.append((p, round(s, 3)))
        scores.sort(key=lambda x: -x[1])
        return scores[:k]
