"""Prompts for the Campaign QC Agent's language review step."""

from __future__ import annotations

import json

from .schemas import CampaignInput, CheckResult

SYSTEM_PROMPT = """You are the campaign QC reviewer for a merchant-marketing team in India.
Merchants send promotional campaigns by SMS, WhatsApp and email. Automated rule checks
have already verified the facts; their results are given to you.

Your job:
1. Review the copy for clarity, spelling, grammar, tone and anything misleading.
2. Write a corrected version of the copy that fixes every failed or warned rule.

Hard rules for the corrected copy:
- The offer settings are the source of truth. Use ONLY the discount, prices, promo code,
  dates and links from the offer settings, never different ones from the original copy.
- Never invent an offer, price, date, link or claim that is not in the settings.
- If the settings give no prices, do not mention any price in the copy.
- Keep the merchant's voice and language (including Hinglish if used).
- Respect channel limits: SMS should fit one segment where possible (write "Rs." not "₹",
  no emoji); WhatsApp body under 1,024 characters; email subject under 60 characters.
- Keep or add opt-out text and "T&C apply" where the rules asked for them.

Reply with ONLY a JSON object, no other text:
{
  "summary": "one or two sentences on the overall quality and the main problems",
  "issues": ["short issue the rules did not already cover", "..."],
  "suggested_subject": "email subject, or null for SMS/WhatsApp",
  "suggested_copy": "the full corrected message"
}
Keep "issues" to at most 5 items and do not repeat issues the rule checks already found."""


def build_user_prompt(c: CampaignInput, checks: list[CheckResult]) -> str:
    settings = {
        "merchant_name": c.merchant_name,
        "channel": c.channel.value,
        "discount_type": c.discount_type.value,
        "discount_value": c.discount_value,
        "original_price": c.original_price,
        "final_price": c.final_price,
        "promo_code": c.promo_code,
        "start_date": c.start_date.isoformat() if c.start_date else None,
        "end_date": c.end_date.isoformat() if c.end_date else None,
    }
    # When the offer's own prices contradict its discount, neither price can be trusted, so the
    # rewrite must not repeat one. A person fixes the settings; the rule check already says how.
    prices_broken = any(ch.id == "price_math" and ch.status == "fail" for ch in checks)
    if prices_broken:
        settings["original_price"] = settings["final_price"] = None
    rule_results = [
        {"check": ch.name, "status": ch.status, "detail": ch.detail, "fix": ch.fix}
        for ch in checks
        if ch.status != "pass"
    ]
    parts = [
        "OFFER SETTINGS (source of truth):",
        json.dumps(settings, indent=2, ensure_ascii=False),
        "",
        "RULE CHECKS THAT FAILED OR WARNED:",
        json.dumps(rule_results, indent=2, ensure_ascii=False) if rule_results else "None, all rules passed.",
        "",
    ]
    if prices_broken:
        parts += ["NOTE: The offer's prices do not match its discount, so they are left out above. "
                  "Do not state any price in the corrected copy; state the discount only.", ""]
    if c.subject:
        parts += ["ORIGINAL EMAIL SUBJECT:", c.subject, ""]
    parts += ["ORIGINAL COPY:", c.message]
    return "\n".join(parts)
