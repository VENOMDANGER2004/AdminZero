"""Rule tools for the Onboarding Document Agent: read fields from text, and validate a merchant record.

The LLM (or the regex reader in rules-only mode) only copies what the document says. Every check
below is plain code, so a wrong GSTIN or a PIN code from another city is caught the same way every time.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

FIELDS = ["business_name", "owner_name", "category", "phone", "email", "address", "city", "pin_code", "gstin", "fssai"]
REQUIRED = ["business_name", "owner_name", "phone", "city", "pin_code"]
LABELS = {
    "business_name": "Business name", "owner_name": "Owner name", "category": "Category", "phone": "Phone",
    "email": "Email", "address": "Address", "city": "City", "pin_code": "PIN code", "gstin": "GSTIN",
    "fssai": "FSSAI licence",
}

# city -> (state, GST state code, PIN prefixes)
CITY_INFO = {
    "Ahmedabad": ("Gujarat", "24", ("380", "382")),
    "Bengaluru": ("Karnataka", "29", ("560", "562")),
    "Chandigarh": ("Chandigarh", "04", ("160",)),
    "Delhi": ("Delhi", "07", ("110",)),
    "Hyderabad": ("Telangana", "36", ("500", "501")),
    "Jaipur": ("Rajasthan", "08", ("302", "303")),
    "Kochi": ("Kerala", "32", ("682", "683")),
    "Kolkata": ("West Bengal", "19", ("700", "711")),
    "Mumbai": ("Maharashtra", "27", ("400", "401")),
    "Pune": ("Maharashtra", "27", ("411", "412")),
}
CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "calcutta": "Kolkata",
                "cochin": "Kochi", "ernakulam": "Kochi", "gurgaon": None}
STATE_NAMES = {code: state for state, code, _ in CITY_INFO.values()}

CATEGORIES = ["Bakery", "Cafe", "Electronics", "Fashion", "Fitness", "Grocery", "Restaurant", "Salon"]
FOOD_CATEGORIES = {"Bakery", "Cafe", "Grocery", "Restaurant"}
MAX_PRICE = 50_000

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")


def gstin_check_char(first14: str) -> str:
    """The 15th GSTIN character is a checksum of the first 14 (a mod-36 Luhn-style sum)."""
    total = 0
    for i, c in enumerate(first14):
        p = GST_CHARS.index(c) * (1 if i % 2 == 0 else 2)
        total += p // 36 + p % 36
    return GST_CHARS[(36 - total % 36) % 36]


def normalize_city(city: str | None) -> str | None:
    if not city:
        return None
    c = city.strip()
    for known in CITY_INFO:
        if c.lower() == known.lower():
            return known
    return CITY_ALIASES.get(c.lower(), c) or c


def clean_phone(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


# ------------------------------------------------------------------ rules-only reader
_KEYS = {
    "business_name": r"(business|shop|store|restaurant|outlet)\s*name|business",
    "owner_name": r"(owner|proprietor|contact)\s*(name)?",
    "category": r"category|type of business|business type",
    "phone": r"phone|mobile|contact number|whatsapp",
    "email": r"e-?mail",
    "address": r"address",
    "city": r"city|town",
    "pin_code": r"pin\s*(code)?|pincode|postal code",
    "gstin": r"gstin|gst\s*(no|number)?",
    "fssai": r"fssai(\s*(licen[cs]e|no|number))?",
}
_ITEM = re.compile(r"^(?P<name>[A-Za-z][^:]*?)\s*(?:[-–:.]+\s*)?(?:(?:₹|rs\.?|inr)\s*)?(?P<price>\d[\d,]*(?:\.\d+)?)?\s*$", re.I)


def read_text(text: str) -> dict:
    """Pull labelled fields and a price list out of plain text, with regular expressions."""
    fields: dict[str, str | None] = {f: None for f in FIELDS}
    items: list[dict] = []
    in_items = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^(menu|price list|items|products|services)\b", line, re.I) or "PRICE LIST" in line.upper():
            in_items = True
            continue
        m = re.match(r"^([A-Za-z][A-Za-z /.-]{1,40}?)\s*\*?\s*:\s*(.*)$", line)
        if m and not in_items:
            key, value = m.group(1).strip().lower(), m.group(2).strip()
            for field, pattern in _KEYS.items():
                if re.fullmatch(pattern, key, re.I) and fields[field] is None:
                    fields[field] = value or None
                    break
            continue
        if in_items:
            im = _ITEM.match(line)
            if im:
                price = im.group("price")
                items.append({"name": im.group("name").strip(" -"), "price": float(price.replace(",", "")) if price else None})
    # Fall back to patterns anywhere in the text for fields without a label.
    flat = " ".join(text.split())
    if not fields["gstin"]:
        g = re.search(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", flat)
        fields["gstin"] = g.group(0) if g else None
    if not fields["email"]:
        e = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", flat)
        fields["email"] = e.group(0) if e else None
    if not fields["phone"]:
        p = re.search(r"(\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b", flat)
        fields["phone"] = p.group(0) if p else None
    return {"fields": fields, "items": items}


# ------------------------------------------------------------------ validation
def _check(cid: str, name: str, status: str, detail: str, fix: str | None = None) -> dict:
    return {"id": cid, "name": name, "status": status, "detail": detail, "fix": fix}


def find_duplicates(name: str | None, city: str | None, merchants: list[dict]) -> list[dict]:
    if not name:
        return []
    n = re.sub(r"[^a-z0-9 ]", "", name.lower()).strip()
    out = []
    for m in merchants:
        other = re.sub(r"[^a-z0-9 ]", "", m["business_name"].lower()).strip()
        ratio = SequenceMatcher(None, n, other).ratio()
        if ratio >= 0.88:
            out.append({**m, "similarity": round(ratio, 2), "same_city": (city or "").lower() == m["city"].lower()})
    return sorted(out, key=lambda d: (-d["same_city"], -d["similarity"]))


def validate(fields: dict, items: list[dict], merchants: list[dict]) -> list[dict]:
    f = {k: (str(v).strip() if v not in (None, "") else None) for k, v in fields.items()}
    city = normalize_city(f.get("city"))
    info = CITY_INFO.get(city or "")
    category = (f.get("category") or "").title() or None
    checks = []

    missing = [LABELS[k] for k in REQUIRED if not f.get(k)]
    checks.append(_check("required", "Required details", "fail" if missing else "pass",
                         f"Missing: {', '.join(missing)}." if missing else "All required details are there.",
                         "Ask the merchant for the missing details." if missing else None))

    if f.get("phone"):
        digits = clean_phone(f["phone"])
        ok = len(digits) == 10 and digits[0] in "6789"
        checks.append(_check("phone", "Mobile number", "pass" if ok else "fail",
                             f"{digits[:5]} {digits[5:]} is a valid Indian mobile number." if ok else
                             f"'{f['phone']}' has {len(digits)} digits; Indian mobile numbers have 10 and start with 6-9.",
                             None if ok else "Call or message the merchant to confirm the number."))

    if f.get("email"):
        ok = bool(EMAIL_RE.match(f["email"]))
        checks.append(_check("email", "Email", "pass" if ok else "fail",
                             "Email looks valid." if ok else f"'{f['email']}' is not a complete email address.",
                             None if ok else "Check the part after @ (for example, gmail.com)."))
    else:
        checks.append(_check("email", "Email", "warn", "No email. Invoices and reports go by email.",
                             "Ask for an email address."))

    if city and not info:
        checks.append(_check("city", "City supported", "warn",
                             f"{city} is not in the city list, so the PIN code and GSTIN state cannot be checked.", None))

    pin = re.sub(r"\s", "", f.get("pin_code") or "")
    if pin:
        if not re.fullmatch(r"[1-8]\d{5}", pin):
            checks.append(_check("pin", "PIN code", "fail", f"'{pin}' is not a valid 6-digit PIN code.",
                                 "Ask the merchant for the PIN code."))
        elif info and not pin.startswith(info[2]):
            other = next((c for c, (_, _, pre) in CITY_INFO.items() if pin.startswith(pre)), None)
            where = f" It looks like a PIN code from {other}." if other else ""
            checks.append(_check("pin", "PIN code matches city", "fail",
                                 f"PIN {pin} does not belong to {city} (expected {' or '.join(p + 'xxx' for p in info[2])}).{where}",
                                 "Confirm the address and PIN code with the merchant."))
        else:
            checks.append(_check("pin", "PIN code matches city", "pass",
                                 f"PIN {pin} is in {city}." if info else f"PIN {pin} has a valid format.", None))

    gstin = (f.get("gstin") or "").replace(" ", "").upper()
    if gstin:
        if not GSTIN_RE.match(gstin):
            checks.append(_check("gstin", "GSTIN", "fail", f"'{gstin}' does not have the 15-character GSTIN format.",
                                 "Ask for a photo of the GST certificate."))
        else:
            problems = []
            state_code = gstin[:2]
            if gstin_check_char(gstin[:14]) != gstin[14]:
                problems.append(f"the last character should be {gstin_check_char(gstin[:14])} (checksum)")
            if info and state_code != info[1]:
                state = STATE_NAMES.get(state_code, f"state code {state_code}")
                problems.append(f"it is registered in {state} ({state_code}), but the business is in {city}, {info[0]} ({info[1]})")
            checks.append(_check("gstin", "GSTIN", "fail" if problems else "pass",
                                 ("GSTIN problem: " + "; ".join(problems) + ".") if problems else
                                 f"Format, state ({STATE_NAMES.get(state_code, state_code)}) and checksum are valid.",
                                 "Ask for a photo of the GST certificate." if problems else None))
    else:
        checks.append(_check("gstin", "GSTIN", "warn", "No GSTIN. That is fine only if the business is not GST-registered.",
                             "Confirm the business is below the GST threshold."))

    if category in FOOD_CATEGORIES:
        fssai = re.sub(r"\s", "", f.get("fssai") or "")
        if not fssai:
            checks.append(_check("fssai", "FSSAI licence", "fail", f"A {category.lower()} sells food and needs an FSSAI licence number.",
                                 "Ask for the 14-digit FSSAI licence or registration number."))
        elif not re.fullmatch(r"[12]\d{13}", fssai):
            checks.append(_check("fssai", "FSSAI licence", "fail", f"'{fssai}' is not a 14-digit FSSAI number.",
                                 "Check the number on the FSSAI certificate."))
        else:
            checks.append(_check("fssai", "FSSAI licence", "pass", "14-digit FSSAI number is present.", None))
    if category and category not in CATEGORIES:
        checks.append(_check("category", "Category", "warn", f"'{category}' is not one of our categories.",
                             f"Pick one of: {', '.join(CATEGORIES)}."))

    if items:
        no_price = [i["name"] for i in items if i.get("price") in (None, "")]
        bad = [i["name"] for i in items if i.get("price") not in (None, "") and not (0 < float(i["price"]) <= MAX_PRICE)]
        names = [i["name"].strip().lower() for i in items]
        dupes = sorted({i["name"] for i in items if names.count(i["name"].strip().lower()) > 1})
        problems = []
        if no_price:
            problems.append(f"no price for {', '.join(no_price)}")
        if bad:
            problems.append(f"price out of range for {', '.join(bad)}")
        status = "fail" if problems else "warn" if dupes else "pass"
        if dupes:
            problems.append(f"listed twice: {', '.join(dupes)}")
        checks.append(_check("items", "Menu / price list", status,
                             f"{len(items)} items: " + "; ".join(problems) + "." if problems else f"{len(items)} items, all with prices.",
                             "Ask the merchant to fill in or fix those prices." if status != "pass" else None))
    else:
        checks.append(_check("items", "Menu / price list", "warn", "No items found.",
                             "The merchant can add products later from the dashboard."))

    dupes = find_duplicates(f.get("business_name"), city, merchants)
    same = [d for d in dupes if d["same_city"]]
    if same:
        d = same[0]
        checks.append(_check("duplicate", "Not already a merchant", "fail",
                             f"{d['business_name']} in {d['city']} is already merchant {d['merchant_id']} "
                             f"(account manager {d['account_manager']}).",
                             "Do not create a new account; pass this to the account manager."))
    elif dupes:
        d = dupes[0]
        checks.append(_check("duplicate", "Not already a merchant", "warn",
                             f"A merchant with a similar name exists in {d['city']} ({d['business_name']}, {d['merchant_id']}). "
                             "This may be a new branch.", "Confirm whether it is the same business."))
    else:
        checks.append(_check("duplicate", "Not already a merchant", "pass", "No existing merchant with this name.", None))
    return checks


def verdict(checks: list[dict]) -> str:
    return "needs_fixes" if any(c["status"] == "fail" for c in checks) else "ready"
