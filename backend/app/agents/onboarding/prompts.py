"""Prompts for reading onboarding documents and campaign banners with a vision LLM."""

from __future__ import annotations

EXTRACT_PROMPT = """You read merchant onboarding documents (signup forms, menus, price lists, certificates) for a
payments company in India. Copy what the document says into JSON.

Rules:
- Copy values EXACTLY as written, including mistakes. Do not correct, complete or reformat anything:
  a 9-digit phone stays 9 digits, a wrong-looking GSTIN stays as written. Our checks find the mistakes.
- Use null for anything that is not on the document. Never guess or invent a value.
- "items" is the menu or price list. Price is a number without the currency sign, or null if no price is written.

Reply with ONLY a JSON object:
{"business_name": null, "owner_name": null, "category": null, "phone": null, "email": null, "address": null,
 "city": null, "pin_code": null, "gstin": null, "fssai": null, "items": [{"name": "...", "price": 0}]}"""

BANNER_PROMPT = """You read the text on a marketing banner image. Copy every piece of text exactly as it appears,
one line per line of the banner, top to bottom. Keep numbers, currency signs, codes and links exactly.
Do not describe the picture, fix spelling or add anything.

Reply with ONLY a JSON object: {"text": "line one\\nline two\\n..."}"""
