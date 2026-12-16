"""Deterministic QC checks. Each check is a plain function the agent calls as a tool.

Rules catch the facts (math, dates, codes, links, limits) reliably; the LLM step
only reviews language and rewrites copy. Every check returns zero or more
CheckResult objects; a check that does not apply returns nothing.
"""

from __future__ import annotations

import math
import re
from datetime import date
from typing import Callable, Iterable
from urllib.parse import urlparse

from .schemas import CampaignInput, Channel, CheckResult, DiscountType

# --------------------------------------------------------------------------- helpers

_SEVERITY = {"pass": 0, "warn": 1, "fail": 2}
Finding = tuple[str, str, str | None]  # (status, detail, fix)


def _combine(check_id: str, name: str, findings: list[Finding], ok_detail: str) -> CheckResult:
    if not findings:
        return CheckResult(id=check_id, name=name, status="pass", detail=ok_detail)
    worst = max(findings, key=lambda f: _SEVERITY[f[0]])[0]
    detail = " ".join(f[1] for f in findings)
    fixes = [f[2] for f in findings if f[2]]
    return CheckResult(id=check_id, name=name, status=worst, detail=detail, fix=" ".join(fixes) or None)


def money(value: float) -> str:
    return f"₹{value:,.0f}" if float(value).is_integer() else f"₹{value:,.2f}"


def _num(text: str) -> float:
    return float(text.replace(",", ""))


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and"))


def full_text(c: CampaignInput) -> str:
    return f"{c.subject}\n{c.message}" if c.subject else c.message


# --------------------------------------------------------------------------- SMS encoding

_GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
_GSM7_EXT = set("^{}\\[~]|€\f")


def sms_segments(text: str) -> tuple[str, int, int, list[str]]:
    """Return (encoding, length in units, segment count, non-GSM characters)."""
    non_gsm = sorted({ch for ch in text if ch not in _GSM7_BASIC and ch not in _GSM7_EXT})
    if not non_gsm:
        units = sum(2 if ch in _GSM7_EXT else 1 for ch in text)
        single, multi, encoding = 160, 153, "GSM-7"
    else:
        units = len(text.encode("utf-16-le")) // 2  # emoji take 2 units
        single, multi, encoding = 70, 67, "Unicode"
    segments = 1 if units <= single else math.ceil(units / multi)
    return encoding, units, segments, non_gsm


# --------------------------------------------------------------------------- text extraction

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
_MONTH_RE = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
)
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?{_MONTH_RE}", re.I)
_MONTH_DAY = re.compile(rf"\b{_MONTH_RE}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)
_NUMERIC_DATE = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})\b")
_RELATIVE_EXPIRY = re.compile(
    r"\b(today only|tonight only|ends (?:today|tonight)|last day|this weekend only|next \d+ hours|24 hours)\b",
    re.I,
)

# "25%", "25 percent" and "25 per cent" all state a percentage (SMS rewrites often spell it out).
_PCT = r"\s*(?:%|per\s?cent\b)"
_PERCENT_AFTER = re.compile(r"(\d{1,3}(?:\.\d+)?)" + _PCT + r"\s*(?:off|discount|cashback|savings?)", re.I)
_PERCENT_BEFORE = re.compile(r"\b(?:flat|up\s*to|upto|save|extra|get)\s*(\d{1,3}(?:\.\d+)?)" + _PCT, re.I)
_RUPEE = r"(?:₹|rs\.?|inr)\s*"
_MONEY = re.compile(rf"{_RUPEE}(\d[\d,]*(?:\.\d+)?)", re.I)
_FLAT_AFTER = re.compile(rf"{_RUPEE}(\d[\d,]*)\s*(?:/-)?\s*(?:off|discount|cashback)", re.I)
_FLAT_BEFORE = re.compile(rf"\b(?:flat|save|get)\s*{_RUPEE}(\d[\d,]*)", re.I)
_CODE_MENTION = re.compile(r"\b(?:code|coupon)\s*[:\-]?\s*([A-Za-z0-9]{3,20})\b", re.I)
_URL = re.compile(r"\b(?:https?://|www\.)[^\s<>()\"']+", re.I)
_BARE_DOMAIN = re.compile(
    r"(?<![@\w.])(?:[a-z0-9-]+\.)+(?:com|in|co|ly|io|me|net|org|shop|store|app|link|gl|gd|at|xyz|site)"
    r"\b(?:/[^\s<>()\"']*)?",
    re.I,
)


def dates_in_text(text: str) -> set[tuple[int, int]]:
    """(day, month) pairs mentioned in the text, Indian DD/MM order for numeric dates."""
    found: set[tuple[int, int]] = set()
    for day, mon in _DAY_MONTH.findall(text):
        found.add((int(day), _MONTHS[mon.lower()[:3]]))
    for mon, day in _MONTH_DAY.findall(text):
        found.add((int(day), _MONTHS[mon.lower()[:3]]))
    for day, mon, _year in _NUMERIC_DATE.findall(text):
        found.add((int(day), int(mon)))
    return {(d, m) for d, m in found if 1 <= d <= 31 and 1 <= m <= 12}


def percents_in_text(text: str) -> set[float]:
    return {float(x) for x in _PERCENT_AFTER.findall(text) + _PERCENT_BEFORE.findall(text)}


def flat_amounts_in_text(text: str) -> set[float]:
    return {_num(x) for x in _FLAT_AFTER.findall(text) + _FLAT_BEFORE.findall(text)}


def money_in_text(text: str) -> set[float]:
    return {_num(x) for x in _MONEY.findall(text)}


def urls_in_text(text: str) -> list[str]:
    """Links with a scheme or www., plus bare domains such as bit.ly/offer."""
    found = _URL.findall(text)
    rest = _URL.sub(" ", text)
    found += _BARE_DOMAIN.findall(rest)
    return [u.rstrip(".,!?;:") for u in found]


def _fmt_day(d: tuple[int, int]) -> str:
    return date(2000, d[1], d[0]).strftime("%d %b")


# --------------------------------------------------------------------------- checks

_PLACEHOLDERS = [
    re.compile(r"\{\{\s*[\w.]*\s*\}\}"),  # {{1}}, {{name}}
    re.compile(r"\{#\w*#\}"),  # DLT {#var#}
    re.compile(r"\{[A-Za-z_][\w ]{0,30}\}"),  # {name}
    re.compile(r"\[[A-Z][A-Z _]{2,30}\]"),  # [MERCHANT NAME]
    re.compile(r"<[A-Z][A-Z_]{2,30}>"),  # <CODE>
    re.compile(r"\b(?:XXX+|TBD|TODO|lorem ipsum)\b", re.I),
]


def check_placeholders(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    text = full_text(c)
    tokens: list[str] = []
    for pattern in _PLACEHOLDERS:
        tokens += [m.group(0) for m in pattern.finditer(text)]
    if tokens:
        shown = ", ".join(dict.fromkeys(tokens).keys())
        yield CheckResult(
            id="placeholders", name="No unfilled placeholders", status="fail",
            detail=f"Unfilled template text found: {shown}. Customers would see this as-is.",
            fix="Replace each placeholder with the real value before sending.",
        )
    else:
        yield CheckResult(id="placeholders", name="No unfilled placeholders", status="pass",
                          detail="No template variables or dummy text left in the copy.")


def check_length(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    name = "Length and channel limits"
    if c.channel == Channel.sms:
        encoding, units, segments, non_gsm = sms_segments(c.message)
        per = 160 if encoding == "GSM-7" else 70
        detail = f"{encoding}, {units} characters, {segments} SMS segment{'s' if segments > 1 else ''} (1 segment = {per} characters)."
        fix = None
        if non_gsm:
            shown = " ".join(non_gsm[:8])
            detail += f" These characters force Unicode, which cuts each SMS to 70 characters: {shown}"
            fix = "Write 'Rs.' instead of '₹' and remove emoji and curly quotes so the SMS uses GSM-7 (160 characters)."
        if segments == 1:
            yield CheckResult(id="length", name=name, status="pass", detail=detail)
        else:
            status = "warn" if segments <= 3 else "fail"
            detail += f" Each customer gets {segments} billed SMS, so this costs {segments}× a single SMS."
            yield CheckResult(id="length", name=name, status=status, detail=detail,
                              fix=fix or "Shorten the message to fit one segment.")
    elif c.channel == Channel.whatsapp:
        n = len(c.message)
        if n > 1024:
            yield CheckResult(id="length", name=name, status="fail",
                              detail=f"{n} characters. WhatsApp template bodies allow at most 1,024.",
                              fix="Cut the body below 1,024 characters.")
        else:
            yield CheckResult(id="length", name=name, status="pass",
                              detail=f"{n} of 1,024 characters allowed in a WhatsApp template body.")
    else:  # email
        findings: list[Finding] = []
        if not c.subject:
            findings.append(("fail", "Email has no subject line.", "Add a subject line."))
        elif len(c.subject) > 60:
            findings.append(("warn", f"Subject is {len(c.subject)} characters; mobile inboxes cut it off after about 60.",
                             "Shorten the subject to 60 characters or fewer, with the offer first."))
        yield _combine("length", name, findings,
                       f"Subject is {len(c.subject or '')} characters, short enough for mobile inboxes.")


def check_discount_match(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    name = "Discount in copy matches the offer"
    text = full_text(c)
    findings: list[Finding] = []
    v = c.discount_value

    if c.discount_type == DiscountType.none:
        advertised = [f"{p:g}%" for p in percents_in_text(text)] + [money(a) for a in flat_amounts_in_text(text)]
        if advertised:
            yield CheckResult(
                id="discount_match", name=name, status="warn",
                detail=f"Copy advertises {', '.join(advertised)} off, but no discount is set up for this campaign.",
                fix="Set up the offer in the campaign settings, or remove the discount from the copy.",
            )
        return

    if v is None or v <= 0:
        yield CheckResult(id="discount_match", name=name, status="fail",
                          detail="A discount type is selected but no discount value is set.",
                          fix="Enter the discount value.")
        return

    if c.discount_type == DiscountType.percent:
        label = f"{v:g}%"
        if v >= 100:
            findings.append(("fail", f"A {label} discount makes the item free or negative.", "Check the discount value."))
        elif v >= 80:
            findings.append(("warn", f"{label} off is unusually high; confirm it is not a typo.", None))
        found = percents_in_text(text)
        wrong = sorted(p for p in found if abs(p - v) > 0.01)
    else:
        label = money(v)
        if c.original_price is not None and v >= c.original_price:
            findings.append(("fail", f"{label} off is more than the price of {money(c.original_price)}.",
                             "Check the discount or the price."))
        found = flat_amounts_in_text(text)
        wrong = sorted(a for a in found if abs(a - v) > 0.5)

    if wrong:
        shown = ", ".join(f"{w:g}%" if c.discount_type == DiscountType.percent else money(w) for w in wrong)
        findings.append(("fail", f"Copy says {shown} off, but the offer is set up as {label} off.",
                         f"Change the copy to {label} off, or fix the offer settings."))
    elif not found:
        findings.append(("warn", f"Copy never states the {label} discount.",
                         f"Mention '{label} off' so customers know the offer."))

    yield _combine("discount_match", name, findings, f"Copy and offer both say {label} off.")


def check_price_math(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    if c.discount_type == DiscountType.none or c.discount_value is None:
        return
    if c.original_price is None or c.final_price is None:
        return
    name = "Price math"
    o, f, v = c.original_price, c.final_price, c.discount_value
    findings: list[Finding] = []
    expected = o * (1 - v / 100) if c.discount_type == DiscountType.percent else o - v
    expected = round(max(expected, 0), 2)
    off_label = f"{v:g}% off" if c.discount_type == DiscountType.percent else f"{money(v)} off"

    if f > o:
        findings.append(("fail", f"Final price {money(f)} is higher than the original {money(o)}.",
                         "Swap or correct the prices."))
    elif abs(f - expected) > max(1.0, 0.005 * o):
        findings.append(("fail", f"{money(o)} with {off_label} is {money(expected)}, not {money(f)}.",
                         f"Set the final price to {money(expected)}, or change the discount."))

    amounts = money_in_text(c.message) - flat_amounts_in_text(c.message)
    if amounts and not any(abs(a - f) <= 1 for a in amounts):
        shown = ", ".join(money(a) for a in sorted(amounts))
        findings.append(("warn", f"Copy shows {shown} but not the final price {money(f)}.",
                         f"Show the final price {money(f)} in the copy."))

    yield _combine("price_math", name, findings, f"{money(o)} with {off_label} = {money(f)}. The math checks out.")


def check_dates(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    name = "Offer dates"
    findings: list[Finding] = []
    has_offer = c.discount_type != DiscountType.none or bool(c.promo_code)
    s, e = c.start_date, c.end_date

    if e is None:
        if has_offer:
            yield CheckResult(id="dates", name=name, status="warn",
                              detail="The offer has no end date, so it could run forever.",
                              fix="Set an end date for the offer.")
        return

    if s and s > e:
        findings.append(("fail", f"Start date {s:%d %b %Y} is after the end date {e:%d %b %Y}.", "Fix the date range."))
    if e < today:
        findings.append(("fail", f"The offer already ended on {e:%d %b %Y}.", "Move the end date forward or drop the campaign."))
    if s and (e - s).days > 90:
        findings.append(("warn", f"The offer runs {(e - s).days} days; long offers are often a date typo.", None))

    if not has_offer:
        # No discount or code, so there is no offer expiry to show. Dates in the copy
        # (an opening day, an event day) are not checked against the end date.
        yield _combine("dates", name, findings,
                       f"Campaign dates are valid (ends {e:%d %b %Y}). No offer, so the copy does not need an end date.")
        return

    mentioned = dates_in_text(full_text(c))
    end_dm = (e.day, e.month)
    relative = _RELATIVE_EXPIRY.search(full_text(c))
    if end_dm not in mentioned:
        others = {d for d in mentioned if not (s and d == (s.day, s.month))}
        if others:
            shown = ", ".join(_fmt_day(d) for d in sorted(others, key=lambda x: (x[1], x[0])))
            findings.append(("fail", f"Copy says {shown}, but the offer ends on {e:%d %b}.",
                             f"Change the date in the copy to {e:%d %b}."))
        elif not relative:
            findings.append(("warn", "Copy does not tell customers when the offer ends.",
                             f"Add 'Valid till {e:%d %b}'."))
    if relative and s and (e - s).days > 1:
        findings.append(("warn", f"Copy says '{relative.group(0)}' but the offer runs {(e - s).days + 1} days.",
                         "Match the urgency wording to the real dates."))

    ok = f"Ends {e:%d %b %Y}, and the copy shows the same date."
    yield _combine("dates", name, findings, ok)


def check_promo_code(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    name = "Promo code"
    text = full_text(c)
    mentioned = {m for m in _CODE_MENTION.findall(text)}
    code = c.promo_code

    if not code:
        if mentioned:
            yield CheckResult(id="promo_code", name=name, status="warn",
                              detail=f"Copy mentions code {', '.join(sorted(mentioned))}, but no promo code is set up, "
                                     "so redemption may fail at checkout.",
                              fix="Set up the code in the campaign settings, or remove it from the copy.")
        return

    findings: list[Finding] = []
    if not re.fullmatch(r"[A-Z0-9]{4,15}", code):
        findings.append(("warn", f"Code '{code}' is not 4–15 capital letters or digits; customers often mistype such codes.",
                         None))
    if code in text:
        pass
    elif code.lower() in text.lower():
        findings.append(("warn", f"Code appears with different capitalisation than '{code}'.",
                         f"Write it exactly as {code}."))
    else:
        others = sorted(m for m in mentioned if m.upper() != code.upper())
        if others:
            findings.append(("fail", f"Copy says code {', '.join(others)}, but the code set up is {code}.",
                             f"Change the copy to use {code}."))
        else:
            findings.append(("fail", f"Promo code {code} is set up but missing from the copy.",
                             f"Add 'Use code {code}'."))
    yield _combine("promo_code", name, findings, f"Code {code} appears exactly as set up.")


_SHORTENERS = {"bit.ly", "tinyurl.com", "goo.gl", "t.co", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "ow.ly", "tiny.cc"}
_PLACEHOLDER_HOSTS = {"example.com", "example.org", "test.com", "domain.com", "yourdomain.com", "website.com", "localhost"}


def check_links(c: CampaignInput, today: date, live_check: Callable[[str], str | None] | None = None) -> Iterable[CheckResult]:
    urls = urls_in_text(full_text(c))
    if not urls:
        return
    name = "Links"
    findings: list[Finding] = []
    for url in dict.fromkeys(urls):
        parsed = urlparse(url if "://" in url else f"http://{url}")
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if "." not in host:
            findings.append(("fail", f"'{url}' is not a valid link.", "Fix the link."))
            continue
        if host in _PLACEHOLDER_HOSTS or "yourdomain" in host:
            findings.append(("fail", f"'{url}' is a placeholder domain.", "Use the real landing page."))
            continue
        if url.lower().startswith("http://"):
            findings.append(("warn", f"'{url}' uses http, which browsers mark as not secure.", "Use https."))
        if host in _SHORTENERS:
            if c.channel == Channel.sms:
                findings.append(("warn", f"'{url}' is a public link shortener. Links in commercial SMS in India "
                                 "must be whitelisted on DLT, and generic shorteners often are not.",
                                 "Use a whitelisted branded link."))
            else:
                findings.append(("warn", f"'{url}' hides its destination, which lowers trust and click-through.",
                                 "Use the full branded link."))
        if live_check:
            problem = live_check(url if "://" in url else f"https://{url}")
            if problem:
                findings.append(("fail", f"'{url}' {problem}.", "Check the landing page."))
    yield _combine("links", name, findings, f"{len(set(urls))} link{'s' if len(set(urls)) > 1 else ''} checked, all look valid.")


_OPT_OUT = re.compile(r"\b(stop|opt[\s-]?out|unsubscribe)\b", re.I)
_TERMS = re.compile(r"(t\s*&\s*c|\btnc\b|\bterms\b|conditions apply)", re.I)


def check_compliance(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    text = full_text(c)
    if c.channel == Channel.email:
        if "unsubscribe" in text.lower():
            yield CheckResult(id="opt_out", name="Opt-out", status="pass", detail="Unsubscribe option is present.")
        else:
            yield CheckResult(id="opt_out", name="Opt-out", status="fail",
                              detail="Promotional email has no unsubscribe option.",
                              fix="Add an unsubscribe link in the footer.")
    else:
        if _OPT_OUT.search(text):
            yield CheckResult(id="opt_out", name="Opt-out", status="pass", detail="Customers are told how to opt out.")
        else:
            yield CheckResult(id="opt_out", name="Opt-out", status="warn",
                              detail="Copy does not tell customers how to stop promotional messages.",
                              fix="Add 'Reply STOP to opt out'.")

    if c.discount_type != DiscountType.none or c.promo_code:
        if _TERMS.search(text):
            yield CheckResult(id="terms", name="Offer terms", status="pass", detail="Offer terms are referenced.")
        else:
            yield CheckResult(id="terms", name="Offer terms", status="warn",
                              detail="Offer has no 'T&C apply' line.", fix="Add 'T&C apply'.")


_RISKY = [
    "guaranteed", "100% free", "risk-free", "risk free", "no strings attached", "lowest price ever",
    "cheapest", "best in india", "you have won", "you've won", "winner", "free money", "act now",
    "click here", "miracle", "once in a lifetime",
]


_CAPS_EXEMPT = {"STOP", "UNSUBSCRIBE"}


def check_claims_and_tone(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    name = "Claims and tone"
    text = full_text(c)
    low = text.lower()
    findings: list[Finding] = []

    risky = [w for w in _RISKY if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", low)]
    if risky:
        findings.append(("warn", f"Risky wording: {', '.join(repr(w) for w in risky)}. Absolute or prize-style claims "
                         "can be misleading and trigger spam filters.",
                         "Replace with specific, provable statements."))

    # Whole alphanumeric tokens, so codes like CHAI10 stay whole and are skipped as codes,
    # not counted as the word "CHAI". Opt-out keywords are required wording, not shouting.
    code = (c.promo_code or "").upper()
    caps = [w for w in re.findall(r"[A-Za-z0-9]+", text)
            if len(w) >= 4 and w.isalpha() and w.isupper() and w != code and w not in _CAPS_EXEMPT]
    if len(caps) >= 3:
        findings.append(("warn", f"{len(caps)} words in ALL CAPS ({', '.join(caps[:4])}…) read as shouting.",
                         "Use normal capitalisation."))

    if "!!" in text or text.count("!") >= 4:
        findings.append(("warn", "Too many exclamation marks.", "Use one at most."))

    yield _combine("claims_tone", name, findings, "No risky claims, shouting or spam-style punctuation.")


_GENERIC_NAME_WORDS = {
    "the", "and", "store", "stores", "shop", "kitchen", "cafe", "restaurant", "boutique", "supplements",
    "foods", "food", "mart", "retail", "india", "pvt", "ltd", "private", "limited", "enterprises", "co",
}


# A sender label at the start of the message, as in "Brew House: 20% off...".
_SENDER_LABEL = re.compile(r"^\s*([A-Z][\w'&.-]*(?:\s+[A-Z&][\w'&.-]*){0,3})\s*:(?!//)")


def _word_in(word: str, text_lower: str) -> bool:
    """Whole-word match that also accepts the word split by a space or symbol ('PeakFit' ~ 'Peak Fit')."""
    pattern = r"[\s&'.-]?".join(re.escape(ch) for ch in word.lower())
    return re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", text_lower) is not None


def check_merchant_name(c: CampaignInput, today: date) -> Iterable[CheckResult]:
    # The promo code and links do not tell customers who is writing (CHAI10 and
    # chaipoint.in are not a mention of Chai Point Cafe), so leave them out.
    text = full_text(c)
    for url in urls_in_text(text):
        text = text.replace(url, " ")
    text = _CODE_MENTION.sub(" ", text)
    if c.promo_code:
        text = re.sub(re.escape(c.promo_code), " ", text, flags=re.I)

    distinctive = [w for w in re.findall(r"[A-Za-z0-9]+", c.merchant_name)
                   if len(w) >= 3 and w.lower() not in _GENERIC_NAME_WORDS]
    # A product word alone ("all chai") is not the name: with two or more distinctive
    # words, at least two must appear ("Chai Point" is enough for Chai Point Cafe).
    needed = min(2, len(distinctive))
    named = _norm(c.merchant_name) in _norm(text) or (
        needed > 0 and sum(_word_in(w, text.lower()) for w in distinctive) >= needed
    )

    if named:
        yield CheckResult(id="merchant_name", name="Merchant named", status="pass",
                          detail=f"'{c.merchant_name}' is named, so customers know who is writing.")
        return

    detail = f"'{c.merchant_name}' is not named in the copy, so customers may not recognise the sender."
    label = _SENDER_LABEL.match(c.message)
    if label:
        detail += f" The copy opens with '{label.group(1)}:', which is not this merchant's name."
    yield CheckResult(id="merchant_name", name="Merchant named", status="warn", detail=detail,
                      fix=f"Mention {c.merchant_name} early in the message.")


ALL_CHECKS: list[Callable[..., Iterable[CheckResult]]] = [
    check_placeholders,
    check_length,
    check_discount_match,
    check_price_math,
    check_dates,
    check_promo_code,
    check_links,
    check_compliance,
    check_claims_and_tone,
    check_merchant_name,
]


def run_all_checks(
    c: CampaignInput, today: date, live_check: Callable[[str], str | None] | None = None
) -> list[CheckResult]:
    results: list[CheckResult] = []
    for check in ALL_CHECKS:
        if check is check_links:
            results.extend(check(c, today, live_check))
        else:
            results.extend(check(c, today))
    return results


def score_checks(checks: list[CheckResult]) -> tuple[str, int, dict[str, int]]:
    counts = {s: sum(1 for ch in checks if ch.status == s) for s in ("pass", "warn", "fail")}
    score = max(0, 100 - 25 * counts["fail"] - 8 * counts["warn"])
    verdict = "blocked" if counts["fail"] else "needs_review" if counts["warn"] else "approved"
    return verdict, score, counts
