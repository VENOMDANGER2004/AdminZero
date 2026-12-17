"""Rule tools for the Adoption & Follow-up Agent: who to follow up with, about what, and draft checks.

Facts come from these functions, never from the LLM:
- which features each plan includes, and which ones a merchant has not switched on
- who is too new (still onboarding) or inactive (a win-back case, not an adoption one)
- whether a draft follows the rules: no invented offers or prices, no pressure, right length
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..merchant_data import Merchant, MerchantData

# Which features each plan includes (fictional, for the demo).
PLAN_FEATURES = {
    "Starter": ["loyalty_program", "feedback_forms"],
    "Growth": ["loyalty_program", "feedback_forms", "sms_campaigns", "whatsapp_campaigns"],
    "Pro": ["loyalty_program", "feedback_forms", "sms_campaigns", "whatsapp_campaigns", "online_store"],
}

FEATURE_INFO = {
    "loyalty_program": {
        "phrase": "a loyalty program",
        "label": "Loyalty program",
        "keywords": ["loyalty", "points", "rewards"],
        "benefit": "rewards repeat customers with points, so they come back more often",
        "setup": "Settings → Loyalty → choose how many points customers earn → turn on",
    },
    "feedback_forms": {
        "phrase": "feedback forms",
        "label": "Feedback forms",
        "keywords": ["feedback", "review", "rating"],
        "benefit": "collects a rating after each order, so problems surface before they become bad reviews",
        "setup": "Settings → Feedback → pick a template → turn on",
    },
    "sms_campaigns": {
        "phrase": "SMS campaigns",
        "label": "SMS campaigns",
        "keywords": ["sms", "text message"],
        "benefit": "sends offers and reminders to customers who opted in, by SMS",
        "setup": "Campaigns → New → SMS → pick an audience",
    },
    "whatsapp_campaigns": {
        "phrase": "WhatsApp campaigns",
        "label": "WhatsApp campaigns",
        "keywords": ["whatsapp"],
        "benefit": "sends updates and offers on WhatsApp, where most customers already are",
        "setup": "Campaigns → New → WhatsApp → connect the business number",
    },
    "online_store": {
        "phrase": "an online store",
        "label": "Online store",
        "keywords": ["online store", "store link", "online shop", "order online"],
        "benefit": "lets customers browse and order online from a shareable link",
        "setup": "Store → Create store → add products → share the link",
    },
}

# Which unused feature to suggest first, by category (the most useful one for that kind of business).
FEATURE_PRIORITY = {
    "Restaurant": ["loyalty_program", "whatsapp_campaigns", "feedback_forms", "online_store", "sms_campaigns"],
    "Cafe": ["loyalty_program", "whatsapp_campaigns", "feedback_forms", "sms_campaigns", "online_store"],
    "Bakery": ["loyalty_program", "whatsapp_campaigns", "online_store", "feedback_forms", "sms_campaigns"],
    "Grocery": ["loyalty_program", "online_store", "whatsapp_campaigns", "sms_campaigns", "feedback_forms"],
    "Fashion": ["online_store", "whatsapp_campaigns", "loyalty_program", "feedback_forms", "sms_campaigns"],
    "Electronics": ["online_store", "feedback_forms", "whatsapp_campaigns", "loyalty_program", "sms_campaigns"],
    "Salon": ["whatsapp_campaigns", "loyalty_program", "feedback_forms", "sms_campaigns", "online_store"],
    "Fitness": ["whatsapp_campaigns", "feedback_forms", "loyalty_program", "sms_campaigns", "online_store"],
}

NEW_MERCHANT_DAYS = 14  # still onboarding: the onboarding team owns these
INACTIVE_DAYS = 14  # no orders for this long: a Win-back case, not an adoption follow-up
DECLINE_RATIO = 0.6  # last 14 days' GMV under 60% of the 14 before: also a Win-back case

CHANNELS = {"whatsapp": 1024, "email": 1500}
SUBJECT_MAX = 60


@dataclass
class Candidate:
    merchant: Merchant
    unused: list[str]
    feature: str
    gmv_30d: float
    orders_30d: int

    def to_dict(self) -> dict:
        return {
            **self.merchant.public(),
            "unused_features": self.unused,
            "suggested_feature": self.feature,
            "gmv_30d": self.gmv_30d,
            "orders_30d": self.orders_30d,
        }


@dataclass
class Selection:
    candidates: list[Candidate] = field(default_factory=list)
    skipped_new: int = 0
    skipped_inactive: int = 0
    fully_adopted: int = 0
    matched: int = 0


def unused_features(m: Merchant) -> list[str]:
    included = PLAN_FEATURES.get(m.plan, [])
    order = FEATURE_PRIORITY.get(m.category, included)
    return [f for f in order if f in included and not m.features.get(f)]


def find_candidates(
    data: MerchantData,
    as_of: date,
    feature: str | None = None,
    account_manager: str | None = None,
    city: str | None = None,
    plan: str | None = None,
    limit: int = 10,
) -> Selection:
    """Merchants with a feature their plan includes but they have not switched on, best first."""
    sel = Selection()
    for m in data.all():
        if account_manager and m.account_manager != account_manager:
            continue
        if city and m.city != city:
            continue
        if plan and m.plan != plan:
            continue
        sel.matched += 1
        unused = unused_features(m)
        if feature:
            unused = [f for f in unused if f == feature]
        if not unused:
            sel.fully_adopted += 1
            continue
        if (as_of - m.onboarded_on).days < NEW_MERCHANT_DAYS:
            sel.skipped_new += 1
            continue
        last = m.last_order_on(as_of)
        if last is None or (as_of - last).days >= INACTIVE_DAYS:
            sel.skipped_inactive += 1
            continue
        prev14 = m.gmv(as_of - timedelta(days=14), 14)
        if prev14 > 0 and m.gmv(as_of, 14) < DECLINE_RATIO * prev14:
            sel.skipped_inactive += 1  # declining fast: hand to the Win-back Agent
            continue
        sel.candidates.append(Candidate(m, unused, unused[0], m.gmv(as_of, 30), m.orders(as_of, 30)))
    # Busiest merchants first: they have the most customers to gain from the feature.
    sel.candidates.sort(key=lambda c: (-len(c.unused), -c.gmv_30d))
    sel.candidates = sel.candidates[:limit]
    return sel


# ---------------------------------------------------------------- draft checks
MONEY_OR_OFFER = re.compile(
    r"(₹|\brs\.?\s*\d|\binr\b|\d+\s*%|\bper\s?cent\b|\bdiscount|\bcashback|\bcoupon|\bpromo code|\bfree trial)", re.I
)
PRESSURE = re.compile(
    r"\b(last chance|act now|hurry|expires?|limited time|guarantee[ds]?|100%|don't miss|urgent)\b", re.I
)
NEXT_STEP = re.compile(r"(\?|\breply\b|\bcall\b|\bset (it )?up\b|\bwalk you through\b|\bshall i\b|\bcan i\b)", re.I)


def check_draft(
    message: str, subject: str | None, channel: str, feature: str, merchant: Merchant
) -> list[dict]:
    """Rule checks on a follow-up draft. Returns [{name, status, detail}] with pass, warn or fail."""
    info = FEATURE_INFO[feature]
    text = f"{subject or ''}\n{message}"
    lower = text.lower()
    out: list[dict] = []

    def add(name: str, ok: bool, detail_ok: str, detail_bad: str, bad: str = "fail") -> None:
        out.append({"name": name, "status": "pass" if ok else bad, "detail": detail_ok if ok else detail_bad})

    mentioned = info["label"].lower() in lower or any(k in lower for k in info["keywords"])
    add("Mentions the feature", mentioned, f"Talks about {info['label']}.",
        f"Does not mention {info['label']}, the feature this follow-up is about.")

    money = MONEY_OR_OFFER.search(text)
    add("No invented offers or prices", money is None, "No prices, discounts or offers.",
        f"Contains '{money.group(0) if money else ''}'. Follow-ups must not promise prices, discounts or offers.")

    pressure = PRESSURE.search(text)
    add("No pressure or false urgency", pressure is None, "Friendly tone, no pressure.",
        f"Contains '{pressure.group(0) if pressure else ''}'. Remove pressure words.")

    greeted = "{first_name}" in message or merchant.first_name.lower() in message.lower()[:80]
    add("Greets the owner by name", greeted, "Opens with the owner's first name.",
        "Does not greet the owner by first name.", bad="warn")

    add("Says it is from AdminZero", "adminzero" in lower,
        "Introduces the account manager as being from AdminZero.",
        "Does not say it is from AdminZero, so the owner may not know who is writing.", bad="warn")

    am_first = merchant.account_manager.split()[0].lower()
    add("Signed by the account manager", am_first in lower, f"Signed by {merchant.account_manager.split()[0]}.",
        f"Not signed by the account manager ({merchant.account_manager}).", bad="warn")

    limit = CHANNELS.get(channel, 1024)
    add("Fits the channel", len(message) <= limit, f"{len(message)} characters (limit {limit}).",
        f"{len(message)} characters, over the {channel} limit of {limit}.")
    if channel == "email":
        ok = bool(subject) and len(subject) <= SUBJECT_MAX
        add("Email subject", ok, f"Subject is {len(subject or '')} characters.",
            "Missing subject." if not subject else f"Subject is {len(subject)} characters (max {SUBJECT_MAX}).")

    add("Clear next step", bool(NEXT_STEP.search(message)), "Asks for a reply or offers help to set it up.",
        "No clear next step, such as offering to help set it up.", bad="warn")
    return out


def verdict(checks: list[dict]) -> str:
    if any(c["status"] == "fail" for c in checks):
        return "needs_edits"
    return "ready"


def template_draft(c: Candidate, channel: str) -> tuple[str | None, str]:
    """A fixed-template draft for rules-only mode."""
    info = FEATURE_INFO[c.feature]
    am = c.merchant.account_manager.split()[0]
    body = (
        f"Hi {{first_name}}, this is {am} from AdminZero. I noticed {c.merchant.business_name} "
        f"has {info['phrase']} included in your {c.merchant.plan} plan, but it is not switched on yet. "
        f"It {info['benefit']}. Setting it up takes about 10 minutes: {info['setup']}. "
        f"Shall I walk you through it on a quick call this week?\n\n{am}"
    )
    subject = f"{info['label']} for {c.merchant.business_name}" if channel == "email" else None
    if subject and len(subject) > SUBJECT_MAX:
        subject = f"Set up {info['label'].lower()}"[:SUBJECT_MAX]
    return subject, body


def fill_name(message: str, merchant: Merchant) -> str:
    return message.replace("{first_name}", merchant.first_name)


def next_monday(d: date) -> date:
    return d + timedelta(days=(7 - d.weekday()) % 7 or 7)
