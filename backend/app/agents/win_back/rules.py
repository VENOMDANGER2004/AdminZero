"""Rule tools for the Win-back Agent: plain-English drivers, the action playbook and message checks."""

from __future__ import annotations

from ..follow_up.rules import FEATURE_INFO, MONEY_OR_OFFER, PRESSURE
from ..merchant_data import FEATURES, Merchant

HIGH_RISK = 0.5
MEDIUM_RISK = 0.2


def band(p: float) -> str:
    return "high" if p >= HIGH_RISK else "medium" if p >= MEDIUM_RISK else "low"


def driver_text(feature: str, value: float) -> str:
    """Describe a feature value in plain English. Written by rules, so the numbers are always right."""
    if feature == "gmv_change_14d":
        return f"GMV {'fell' if value < 0 else 'rose'} {abs(value):.0%} in the last 14 days vs the 14 before"
    if feature == "trend_28d":
        if value <= -1:
            return "Daily GMV has been falling steeply for 28 days"
        if abs(value) < 0.1:
            return "Daily GMV has been flat for 28 days"
        return f"Daily GMV {'fell' if value < 0 else 'rose'} about {abs(value):.0%} across the last 28 days"
    if feature == "days_since_last_order":
        return "Ordered today" if value == 0 else f"Last order {int(value)} day{'s' if value != 1 else ''} ago"
    if feature == "zero_order_days_14d":
        return f"No orders on {round(value * 14)} of the last 14 days"
    if feature == "repeat_share_28d":
        return f"Repeat customers are {value:.0%} of orders"
    if feature == "campaigns_28d":
        return f"{int(value)} campaign{'s' if value != 1 else ''} sent in the last 28 days"
    if feature == "features_adopted":
        return f"Uses {int(value)} of 5 product features"
    if feature == "tenure_years":
        return f"With us for {value * 12:.0f} months"
    return f"{feature}: {value}"


# The retention playbook. The LLM may only pick from these; it cannot invent offers.
ACTIONS = {
    "am_call": {
        "title": "Account manager call within 48 hours",
        "why": "Ask what changed: a new competitor, a staff change, a problem with the product.",
    },
    "health_check": {
        "title": "Check the store and payment setup",
        "why": "Many days with no orders can mean something is broken, not that customers left.",
    },
    "reactivation_campaign": {
        "title": "Help send a re-activation campaign",
        "why": "Remind past customers the business is open, with the merchant's own message.",
    },
    "loyalty_setup": {
        "title": "Offer to set up the loyalty program",
        "why": "Repeat customers keep coming back when they earn rewards.",
    },
    "feature_session": {
        "title": "20-minute session on unused features",
        "why": "Merchants who use more of the product stay longer.",
    },
}


def pick_actions(drivers: list[dict], m: Merchant) -> list[str]:
    """Rule-based actions from the top drivers. Always starts with a call for high-risk merchants."""
    top = [d["feature"] for d in drivers if d["contribution"] > 0][:3]
    acts = ["am_call"]
    if "zero_order_days_14d" in top or "days_since_last_order" in top:
        acts.append("health_check")
    if "campaigns_28d" in top or "gmv_change_14d" in top or "trend_28d" in top:
        acts.append("reactivation_campaign")
    if "repeat_share_28d" in top and not m.features.get("loyalty_program"):
        acts.append("loyalty_setup")
    if sum(1 for f in FEATURES if m.features.get(f)) <= 2:
        acts.append("feature_session")
    return list(dict.fromkeys(acts))[:4]


def check_message(message: str, m: Merchant) -> list[dict]:
    out = []

    def add(name, ok, good, bad, level="fail"):
        out.append({"name": name, "status": "pass" if ok else level, "detail": good if ok else bad})

    money = MONEY_OR_OFFER.search(message)
    add("No invented offers or prices", money is None, "No prices, discounts or offers.",
        f"Contains '{money.group(0) if money else ''}'. Win-back messages must not promise discounts.")
    pressure = PRESSURE.search(message)
    add("No pressure or false urgency", pressure is None, "Friendly tone.",
        f"Contains '{pressure.group(0) if pressure else ''}'.")
    add("Does not mention churn scores", not any(w in message.lower() for w in ("churn", "risk score", "at risk")),
        "Does not tell the merchant about internal risk scores.",
        "Mentions churn or risk. Merchants should not see internal scores.")
    add("Greets the owner by name", "{first_name}" in message or m.first_name.lower() in message.lower()[:80],
        "Opens with the owner's first name.", "Does not greet the owner by first name.", "warn")
    add("Says it is from AdminZero", "adminzero" in message.lower(),
        "Introduces the account manager as being from AdminZero.",
        "Does not say it is from AdminZero, so the owner may not know who is writing.", "warn")
    add("Fits WhatsApp", len(message) <= 1024, f"{len(message)} characters.",
        f"{len(message)} characters, over the 1,024 limit.")
    return out


def template_plan(m: Merchant, drivers: list[dict], actions: list[str]) -> tuple[list[str], str]:
    am = m.account_manager.split()[0]
    facts = [driver_text(d["feature"], d["value"]) for d in drivers if d["contribution"] > 0][:3]
    points = [f"Fact: {f}." for f in facts] + [f"Do: {ACTIONS[a]['title']}." for a in actions]
    message = (
        f"Hi {{first_name}}, this is {am} from AdminZero. I was looking at {m.business_name}'s account and "
        f"wanted to check in: how has business been the last few weeks? If anything on our side is getting "
        f"in the way, I would like to help fix it. Can I give you a quick call this week?\n\n{am}"
    )
    return points, message


def unused_feature_labels(m: Merchant) -> list[str]:
    return [FEATURE_INFO[f]["label"] for f in FEATURES if not m.features.get(f)]
