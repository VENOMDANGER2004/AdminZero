"""Run the Campaign QC Agent against a set of hand-picked cases on a running backend.

Start the backend first (uvicorn app.main:app --reload), then from backend/:
    python -X utf8 scripts/try_cases.py
Dates are relative to today, so the results stay the same whenever you run it.
"""

import json
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

API = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000") + "/api/agents/campaign-qc"
t = date.today()


def d(n: int) -> date:
    return t + timedelta(days=n)


def post(body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(API + "/run", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def show(label: str, body: dict) -> None:
    code, r = post(body)
    print(f"\n=== {label}  [HTTP {code}]")
    if code != 200:
        for e in r.get("detail", []):
            print("  rejected:", ".".join(map(str, e.get("loc", []))), "-", e.get("msg"))
        return
    print(f"  verdict={r['verdict']} score={r['score']} counts={r['counts']}")
    for c in r["checks"]:
        if c["status"] != "pass":
            print(f"  [{c['status']}] {c['name']}: {c['detail']}")


NO_OFFER = {"discount_type": "none", "discount_value": None, "original_price": None,
            "final_price": None, "promo_code": None}

base = dict(
    merchant_name="Chai Point Cafe", channel="sms",
    message=(f"Chai Point Cafe: 10% off all chai, Rs. 100 now Rs. 90. Code CHAI10. "
             f"Valid till {d(5):%d %b}. T&C apply. Reply STOP to opt out."),
    discount_type="percent", discount_value=10, original_price=100, final_price=90,
    promo_code="CHAI10", start_date=d(0).isoformat(), end_date=d(5).isoformat(),
)
valid_till = f"Valid till {d(5):%d %b}."

CASES = {
    "A1 Clean SMS (control)": {},
    "A2 SMS too long": {"message": base["message"] + " Fresh snacks and hot chai every day at our new outlet." * 6},
    "A3 Flat discount, price math wrong": {
        "discount_type": "flat", "discount_value": 20,
        "message": f"Chai Point Cafe: flat Rs. 20 off, Rs. 100 now Rs. 90. Code CHAI10. {valid_till} T&C apply. Reply STOP to opt out."},
    "A4 End date before start date": {
        "start_date": d(5).isoformat(), "end_date": d(1).isoformat(),
        "message": base["message"].replace(f"{d(5):%d %b}", f"{d(1):%d %b}")},
    "A5 Offer starts in 30 days": {
        "start_date": d(30).isoformat(), "end_date": d(35).isoformat(),
        "message": base["message"].replace(f"{d(5):%d %b}", f"{d(35):%d %b}")},
    "A6 No opt-out, no T&C, hype words": {
        "message": f"Chai Point Cafe: BEST chai in India, 100% GUARANTEED! 10% off, Rs. 100 now Rs. 90. Code CHAI10. {valid_till}"},
    "A7 Promo code missing from copy": {
        "message": f"Chai Point Cafe: 10% off all chai, Rs. 100 now Rs. 90. {valid_till} T&C apply. Reply STOP to opt out."},
    "A8 Different brand name in copy": {
        "message": base["message"].replace("Chai Point Cafe", "Brew House").replace("all chai", "all coffee")},
    "A9 WhatsApp with http link": {
        "channel": "whatsapp", "message": base["message"] + " Order: http://chaipoint.example/order"},
    "A10 Announcement, no offer": {
        **NO_OFFER, "start_date": d(3).isoformat(), "end_date": d(10).isoformat(),
        "message": f"Chai Point Cafe opens at our new Sector 17 outlet on {d(3):%d %b}! Reply STOP to opt out."},
    "A11 Two caps words + 'Reply STOP'": {
        "message": f"Chai Point Cafe: BEST chai, GREAT deal. 10% off, Rs. 100 now Rs. 90. Code CHAI10. {valid_till} T&C apply. Reply STOP to opt out."},
    "B1 Invalid: empty message": {"message": ""},
    "B2 Invalid: negative discount": {"discount_value": -5},
    "B3 Invalid: unknown channel": {"channel": "telegram"},
}

if __name__ == "__main__":
    for ex in json.load(urllib.request.urlopen(API + "/examples")):
        show("EXAMPLE " + ex["label"], ex["campaign"])
    for label, patch in CASES.items():
        show(label, {**base, **patch})
