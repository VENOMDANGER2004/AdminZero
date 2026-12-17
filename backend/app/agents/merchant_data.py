"""Fictional merchant data shared by the Follow-up and Win-back agents.

Reads data/merchants.csv and data/daily_metrics.csv (made by data/generate_data.py) into memory.
"Today" for these agents is the last day in the data, so results do not change from day to day.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

FEATURES = ["loyalty_program", "sms_campaigns", "whatsapp_campaigns", "feedback_forms", "online_store"]

# A greeting ends at punctuation or a line break; without one, nothing is removed and the placeholder is
# put in front, so no part of the message is ever lost.
_GREETING = re.compile(
    r"^(?:hi|hello|hey|dear|namaste|namaskar)\b[^,!.:;\n\-\u2013\u2014]{0,30}(?:[,!.:;\-\u2013\u2014]|(?=\n))(?P<ws>\s*)",
    re.I)


def fix_greeting(message: str) -> str:
    """Make an LLM-written message open with the "Hi {first_name}," placeholder.

    The LLM never sees the owner's name, and sometimes writes one anyway (often the business name,
    e.g. "Hi Kesar," for Kesar Coffee Co). Any opening greeting is replaced with the placeholder, so the
    real first name from the data is filled in later.
    """
    body = message.strip()
    if body.startswith("Hi {first_name},"):
        return body
    m = _GREETING.match(body)
    if not m:
        return "Hi {first_name}, " + body
    sep = "\n\n" if "\n" in m.group("ws") else " "
    return "Hi {first_name}," + sep + body[m.end():]


@dataclass(frozen=True)
class Day:
    date: date
    orders: int
    gmv: float
    new_customers: int
    repeat_customers: int
    campaigns_sent: int


@dataclass
class Merchant:
    merchant_id: str
    business_name: str
    category: str
    city: str
    plan: str
    onboarded_on: date
    account_manager: str
    owner_name: str
    owner_email: str
    features: dict[str, bool]
    last_active_on: date
    days: list[Day] = field(default_factory=list)

    @property
    def first_name(self) -> str:
        return self.owner_name.split()[0] if self.owner_name else "there"

    def window(self, end: date, n_days: int) -> list[Day]:
        """Days in (end - n_days, end], i.e. the n_days ending on `end`."""
        start = end - timedelta(days=n_days - 1)
        return [d for d in self.days if start <= d.date <= end]

    def gmv(self, end: date, n_days: int) -> float:
        return round(sum(d.gmv for d in self.window(end, n_days)), 2)

    def orders(self, end: date, n_days: int) -> int:
        return sum(d.orders for d in self.window(end, n_days))

    def last_order_on(self, end: date) -> date | None:
        for d in reversed(self.days):
            if d.date <= end and d.orders > 0:
                return d.date
        return None

    def public(self) -> dict:
        """Fields safe to show and to send to an LLM (no owner name or email)."""
        return {
            "merchant_id": self.merchant_id,
            "business_name": self.business_name,
            "category": self.category,
            "city": self.city,
            "plan": self.plan,
            "account_manager": self.account_manager,
            "onboarded_on": self.onboarded_on.isoformat(),
        }


class MerchantData:
    def __init__(self, data_dir: str | Path = DEFAULT_DATA_DIR) -> None:
        data_dir = Path(data_dir)
        self.merchants: dict[str, Merchant] = {}
        with open(data_dir / "merchants.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.merchants[r["merchant_id"]] = Merchant(
                    merchant_id=r["merchant_id"],
                    business_name=r["business_name"],
                    category=r["category"],
                    city=r["city"],
                    plan=r["plan"],
                    onboarded_on=date.fromisoformat(r["onboarded_on"]),
                    account_manager=r["account_manager"],
                    owner_name=r["owner_name"],
                    owner_email=r["owner_email"],
                    features={f: r[f] == "1" for f in FEATURES},
                    last_active_on=date.fromisoformat(r["last_active_on"]),
                )
        dates: list[date] = []
        with open(data_dir / "daily_metrics.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                d = date.fromisoformat(r["date"])
                dates.append(d)
                m = self.merchants.get(r["merchant_id"])
                if m:
                    m.days.append(Day(d, int(r["orders"]), float(r["gmv"]), int(r["new_customers"]),
                                      int(r["repeat_customers"]), int(r["campaigns_sent"])))
        for m in self.merchants.values():
            m.days.sort(key=lambda x: x.date)
        self.start = min(dates)
        self.end = max(dates)

    def get(self, merchant_id: str) -> Merchant | None:
        return self.merchants.get(merchant_id)

    def all(self) -> list[Merchant]:
        return list(self.merchants.values())
