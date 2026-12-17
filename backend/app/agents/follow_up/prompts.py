"""Prompts for the Adoption & Follow-up Agent's drafting step."""

from __future__ import annotations

import json

from .rules import FEATURE_INFO, Candidate

SYSTEM_PROMPT = """You draft short follow-up messages from an account manager at AdminZero (the software small
merchants in India use for orders and campaigns) to merchants.
Each merchant pays for a plan that includes a feature they have not switched on. The message should
help them see why it is useful for their kind of business and offer to help set it up.

Hard rules:
- Start with "Hi {first_name}," exactly like that. {first_name} is filled in later; never write a name there.
- Say early on that you are the account manager from AdminZero (for example "this is Viraj from AdminZero").
- Sign off with the account manager's first name.
- Mention the feature by name. Use only the benefit and setup steps given; do not invent features.
- No prices, discounts, offers, percentages, cashback or free trials. The feature is already in their plan.
- No pressure words: no "last chance", "hurry", "limited time", "guaranteed".
- End with one clear next step, such as offering a short call to set it up.
- WhatsApp: under 600 characters, friendly and plain. Email: a subject under 60 characters and a body
  under 1,200 characters.
- Plain English; a little Hinglish is fine if it sounds natural.

Reply with ONLY a JSON object:
{"drafts": [{"merchant_id": "...", "subject": "email subject or null", "message": "..."}]}
Write exactly one draft per merchant, in the same order."""


def build_user_prompt(candidates: list[Candidate], channel: str) -> str:
    items = []
    for c in candidates:
        info = FEATURE_INFO[c.feature]
        items.append({
            "merchant_id": c.merchant.merchant_id,
            "business_name": c.merchant.business_name,
            "category": c.merchant.category,
            "city": c.merchant.city,
            "plan": c.merchant.plan,
            "account_manager_first_name": c.merchant.account_manager.split()[0],
            "feature": info["label"],
            "benefit": info["benefit"],
            "setup_steps": info["setup"],
            "orders_last_30_days": c.orders_30d,
        })
    return f"CHANNEL: {channel}\nMERCHANTS:\n{json.dumps(items, indent=2, ensure_ascii=False)}"
