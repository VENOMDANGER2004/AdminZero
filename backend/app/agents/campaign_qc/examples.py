"""Demo campaigns for the website's "Load example" buttons. Dates are relative to
today so the examples never go stale. All merchants are fictional."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def example_campaigns(today: date | None = None) -> list[dict[str, Any]]:
    t = today or date.today()
    clean_end = t + timedelta(days=10)
    broken_end = t + timedelta(days=7)
    wrong_day = broken_end + timedelta(days=3)
    expired_start = t - timedelta(days=20)
    expired_end = t - timedelta(days=2)

    return [
        {
            "label": "Clean WhatsApp offer",
            "description": "A well-built campaign that should pass.",
            "campaign": {
                "merchant_name": "Kesar Kitchen",
                "channel": "whatsapp",
                "message": (
                    "Hi! Kesar Kitchen is celebrating the season. Get 20% off on all thalis: "
                    f"Rs. 500 meals now just Rs. 400. Use code KESAR20 at checkout. "
                    f"Valid till {clean_end:%d %b}. T&C apply.\n"
                    "Order here: https://kesarkitchen.in/order\n"
                    "Reply STOP to opt out."
                ),
                "discount_type": "percent",
                "discount_value": 20,
                "original_price": 500,
                "final_price": 400,
                "promo_code": "KESAR20",
                "start_date": t.isoformat(),
                "end_date": clean_end.isoformat(),
            },
        },
        {
            "label": "Broken SMS blast",
            "description": "Wrong discount, wrong code, wrong date, bad math and more.",
            "campaign": {
                "merchant_name": "PeakFit Supplements",
                "channel": "sms",
                "message": (
                    "Hey {name}! MEGA SALE at PeakFit 💪 FLAT 30% OFF on whey protein, "
                    "now only ₹1600!! GUARANTEED results. Use code FIT20. "
                    f"Hurry, ends {wrong_day:%d %b}! Shop: bit.ly/peakfit-sale"
                ),
                "discount_type": "percent",
                "discount_value": 25,
                "original_price": 2000,
                "final_price": 1600,
                "promo_code": "FIT25",
                "start_date": t.isoformat(),
                "end_date": broken_end.isoformat(),
            },
        },
        {
            "label": "Expired email campaign",
            "description": "Offer already ended, long subject, no unsubscribe link.",
            "campaign": {
                "merchant_name": "Loom & Leaf Boutique",
                "channel": "email",
                "subject": "Our biggest festive collection sale is here with flat Rs. 300 off on everything you love",
                "message": (
                    "Dear customer,\n\nOur festive collection has arrived at Loom & Leaf Boutique. "
                    "Enjoy flat Rs. 300 off on kurtas and sarees above Rs. 1,499 with code LOOM300. "
                    f"Offer valid till {expired_end:%d %b}. T&C apply.\n\n"
                    "Shop now: https://loomandleaf.in/festive\n\nWarm regards,\nLoom & Leaf Boutique"
                ),
                "discount_type": "flat",
                "discount_value": 300,
                "promo_code": "LOOM300",
                "start_date": expired_start.isoformat(),
                "end_date": expired_end.isoformat(),
            },
        },
    ]


BANNER_SAMPLES = {
    "good_banner": ("Good banner", "Matches its offer settings: 20% off, Rs. 500 to Rs. 400, code KESAR20, this weekend."),
    "bad_banner": ("Broken banner", "Says 30% off and code FIT20, but the offer is 25% with code FIT25, and it promises results."),
}


def banner_settings(sample_id: str, today: date | None = None) -> dict[str, Any]:
    """Offer settings that go with each sample banner. The good banner runs this coming weekend."""
    t = today or date.today()
    saturday = t + timedelta(days=(5 - t.weekday()) % 7)
    if sample_id == "good_banner":
        return {"merchant_name": "Kesar Kitchen", "discount_type": "percent", "discount_value": 20,
                "original_price": 500, "final_price": 400, "promo_code": "KESAR20",
                "start_date": saturday.isoformat(), "end_date": (saturday + timedelta(days=1)).isoformat()}
    return {"merchant_name": "PeakFit Supplements", "discount_type": "percent", "discount_value": 25,
            "original_price": 2000, "final_price": 1600, "promo_code": "FIT25",
            "start_date": t.isoformat(), "end_date": (t + timedelta(days=7)).isoformat()}
