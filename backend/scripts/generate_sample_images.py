"""Draw the sample documents for the Onboarding Agent and the sample banners for Campaign QC.

    pip install pillow   (only this script needs it; the app does not)
    python scripts/generate_sample_images.py

Writes a PNG and a text version of each to data/onboarding_samples/ and data/banner_samples/.
Every business, person, number and licence here is fictional.
"""

from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts")]

GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gst_check(first14: str) -> str:
    s = 0
    for i, c in enumerate(first14):
        p = GST_CHARS.index(c) * (1 if i % 2 == 0 else 2)
        s += p // 36 + p % 36
    return GST_CHARS[(36 - s % 36) % 36]


def font(bold: bool = False, size: int = 28) -> ImageFont.FreeTypeFont:
    names = ["arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["arial.ttf", "DejaVuSans.ttf"]
    for d in FONT_DIRS:
        for n in names:
            if (d / n).exists():
                return ImageFont.truetype(str(d / n), size)
    return ImageFont.load_default()


FORMS = {
    "clean_form": {
        "label": "Clean signup form",
        "description": "A restaurant in Pune with every detail correct.",
        "fields": {
            "Business name": "Saffron Spice Kitchen",
            "Owner name": "Ritika Menon",
            "Category": "Restaurant",
            "Phone": "+91 98201 45678",
            "Email": "ritika@example.in",
            "Address": "14, Lane 5, Koregaon Park",
            "City": "Pune",
            "PIN code": "411001",
            "GSTIN": "27AAKFS4821K1Z" + gst_check("27AAKFS4821K1Z"),
            "FSSAI licence": "11524998000317",
        },
        "items": [("Paneer Butter Masala", "280"), ("Dal Makhani", "220"), ("Veg Biryani", "250"),
                  ("Butter Naan", "60"), ("Masala Chaas", "70"), ("Gulab Jamun (2 pcs)", "90")],
    },
    "form_with_mistakes": {
        "label": "Form with mistakes",
        "description": "A Mumbai cafe with a short phone number, a Gujarat PIN and GSTIN, and a missing price.",
        "fields": {
            "Business name": "Chai Tapri Express",
            "Owner name": "Arjun Kale",
            "Category": "Cafe",
            "Phone": "98765 4321",
            "Email": "arjun.kale@example",
            "Address": "Shop 3, Station Road, Dadar West",
            "City": "Mumbai",
            "PIN code": "380015",
            "GSTIN": "24AAGCC5521M1ZK",
            "FSSAI licence": "",
        },
        "items": [("Cutting Chai", "20"), ("Masala Chai", "30"), ("Bun Maska", ""), ("Vada Pav", "25"),
                  ("Cutting Chai", "20")],
    },
    "duplicate_merchant": {
        "label": "Merchant we already have",
        "description": "A signup for Peak Cafe in Mumbai, which is already a merchant.",
        "fields": {
            "Business name": "Peak Cafe",
            "Owner name": "Kavya Rao",
            "Category": "Cafe",
            "Phone": "99300 11223",
            "Email": "kavya@example.in",
            "Address": "22, Hill Road, Bandra West",
            "City": "Mumbai",
            "PIN code": "400050",
            "GSTIN": "27AAPCP7310Q1Z" + gst_check("27AAPCP7310Q1Z"),
            "FSSAI licence": "11522034000561",
        },
        "items": [("Cappuccino", "180"), ("Cold Brew", "220"), ("Avocado Toast", "320")],
    },
}

BANNERS = {
    "good_banner": {
        "label": "Good banner",
        "description": "Matches its offer settings: 20% off, Rs. 500 to Rs. 400, code KESAR20.",
        "bg": ((122, 30, 22), (214, 96, 36)),
        "lines": [("KESAR KITCHEN", 40, True), ("Festive Thali Fest", 64, True), ("20% OFF on all thalis", 52, True),
                  ("Rs. 500 meals now just Rs. 400", 40, False), ("Use code KESAR20  ·  This weekend only", 40, True),
                  ("Order: kesarkitchen.in/order   ·   T&C apply", 28, False)],
        "settings": {"merchant_name": "Kesar Kitchen", "discount_type": "percent", "discount_value": 20,
                     "original_price": 500, "final_price": 400, "promo_code": "KESAR20"},
    },
    "bad_banner": {
        "label": "Broken banner",
        "description": "Says 30% off and code FIT20, but the offer is 25% with code FIT25; promises results.",
        "bg": ((12, 18, 40), (30, 90, 160)),
        "lines": [("PEAKFIT SUPPLEMENTS", 40, True), ("MEGA SALE", 72, True), ("FLAT 30% OFF whey protein", 50, True),
                  ("Now only ₹1600!!  GUARANTEED results", 38, False), ("Use code FIT20", 44, True),
                  ("Shop: bit.ly/peakfit-sale", 28, False)],
        "settings": {"merchant_name": "PeakFit Supplements", "discount_type": "percent", "discount_value": 25,
                     "original_price": 2000, "final_price": 1600, "promo_code": "FIT25"},
    },
}


def form_text(doc: dict) -> str:
    lines = ["MERCHANT SIGNUP FORM", ""]
    lines += [f"{k}: {v}" for k, v in doc["fields"].items()]
    lines += ["", "MENU / PRICE LIST"]
    lines += [f"{name} - {'Rs. ' + price if price else ''}".rstrip(" -") for name, price in doc["items"]]
    return "\n".join(lines) + "\n"


def draw_form(doc: dict, seed: int) -> Image.Image:
    rng = random.Random(seed)
    w, h = 1100, 1450
    img = Image.new("RGB", (w, h), (250, 248, 242))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 120], fill=(31, 41, 55))
    d.text((60, 32), "Merchant signup form", font=font(True, 44), fill=(255, 255, 255))
    d.text((60, 84), "Please write clearly. All fields marked * are required.", font=font(False, 22), fill=(203, 213, 225))
    y = 170
    label_f, value_f = font(True, 24), font(False, 30)
    for k, v in doc["fields"].items():
        req = "*" if k in ("Business name", "Owner name", "Phone", "City", "PIN code") else ""
        d.text((60, y), f"{k}{req}", font=label_f, fill=(75, 85, 99))
        d.line([(330, y + 36), (1040, y + 36)], fill=(180, 180, 180), width=2)
        d.text((340 + rng.randint(-4, 4), y - 2 + rng.randint(-2, 2)), v, font=value_f, fill=(20, 40, 110))
        y += 66
    y += 24
    d.text((60, y), "Menu / price list", font=font(True, 30), fill=(31, 41, 55))
    y += 54
    d.rectangle([60, y, 1040, y + 44], fill=(229, 231, 235))
    d.text((80, y + 8), "Item", font=label_f, fill=(55, 65, 81))
    d.text((820, y + 8), "Price (Rs.)", font=label_f, fill=(55, 65, 81))
    y += 52
    for name, price in doc["items"]:
        d.text((80, y), name, font=value_f, fill=(20, 40, 110))
        d.text((830, y), price, font=value_f, fill=(20, 40, 110))
        d.line([(60, y + 42), (1040, y + 42)], fill=(220, 220, 220), width=1)
        y += 52
    d.text((60, h - 70), "Signature: ____________________     Date: ____________", font=font(False, 24), fill=(107, 114, 128))
    img = img.rotate(rng.uniform(-0.8, 0.8), resample=Image.BICUBIC, expand=False, fillcolor=(236, 234, 228))
    return img.filter(ImageFilter.GaussianBlur(0.4))


def draw_banner(b: dict) -> Image.Image:
    w, h = 1200, 628
    img = Image.new("RGB", (w, h))
    top, bottom = b["bg"]
    for yy in range(h):
        t = yy / h
        ImageDraw.Draw(img).line([(0, yy), (w, yy)], fill=tuple(int(a + (c - a) * t) for a, c in zip(top, bottom)))
    d = ImageDraw.Draw(img)
    d.ellipse([820, -160, 1360, 380], outline=(255, 255, 255), width=3)
    y = 60
    for text, size, bold in b["lines"]:
        f = font(bold, size)
        d.text((70, y), text, font=f, fill=(255, 255, 255) if bold else (255, 236, 210))
        y += int(size * 1.45)
    return img


def main() -> None:
    out = ROOT / "data" / "onboarding_samples"
    out.mkdir(parents=True, exist_ok=True)
    for i, (sid, doc) in enumerate(FORMS.items()):
        draw_form(doc, i).save(out / f"{sid}.png", optimize=True)
        (out / f"{sid}.txt").write_text(form_text(doc), encoding="utf-8")
    out = ROOT / "data" / "banner_samples"
    out.mkdir(parents=True, exist_ok=True)
    for sid, b in BANNERS.items():
        draw_banner(b).save(out / f"{sid}.png", optimize=True)
        (out / f"{sid}.txt").write_text("\n".join(t for t, _, _ in b["lines"]) + "\n", encoding="utf-8")
    print("Wrote samples to data/onboarding_samples and data/banner_samples")


if __name__ == "__main__":
    main()
