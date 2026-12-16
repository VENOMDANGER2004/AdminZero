"""Generate fictional merchant data for the Report, Follow-up and Win-back agents.

    python data/generate_data.py            # writes merchants.csv and daily_metrics.csv here
    python data/generate_data.py --merchants 100 --days 120

Everything is synthetic (Faker, fixed seed), so it is safe to publish and demo.
About 15% of merchants are given a declining trend so churn and win-back have something to find.
"""

from __future__ import annotations

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

CATEGORIES = {
    "Restaurant": (18, 450), "Cafe": (25, 260), "Fashion": (6, 1800), "Grocery": (40, 650),
    "Salon": (8, 900), "Fitness": (4, 2200), "Bakery": (30, 320), "Electronics": (3, 6500),
}
CITIES = ["Bengaluru", "Mumbai", "Delhi", "Pune", "Hyderabad", "Chandigarh", "Jaipur", "Kolkata", "Ahmedabad", "Kochi"]
PREFIXES = ["Kesar", "Neel", "Saffron", "Urban", "Desi", "Royal", "Green", "Golden", "Moti", "Aroma", "Lotus", "Peak",
            "Tulsi", "Sunrise", "Chandni", "Mango", "Coastal", "Heritage", "Spice", "Silver"]
SUFFIX = {
    "Restaurant": ["Kitchen", "Dhaba", "Bistro", "Thali House"], "Cafe": ["Cafe", "Brew Bar", "Coffee Co"],
    "Fashion": ["Boutique", "Threads", "Studio"], "Grocery": ["Mart", "Kirana", "Fresh Store"],
    "Salon": ["Salon", "Unisex Salon", "Beauty Lounge"], "Fitness": ["Fitness", "Gym", "Yoga Studio"],
    "Bakery": ["Bakers", "Patisserie", "Bake House"], "Electronics": ["Electronics", "Digital", "Mobile Hub"],
}
FEATURES = ["loyalty_program", "sms_campaigns", "whatsapp_campaigns", "feedback_forms", "online_store"]
PLANS = [("Starter", 0.5), ("Growth", 0.35), ("Pro", 0.15)]


def generate(n_merchants: int, days: int, seed: int, out_dir: Path, end: date) -> None:
    rng = random.Random(seed)
    fake = Faker("en_IN")
    Faker.seed(seed)
    managers = [fake.name() for _ in range(6)]
    start = end - timedelta(days=days - 1)

    merchants, metrics, used = [], [], set()
    for i in range(1, n_merchants + 1):
        category = rng.choice(list(CATEGORIES))
        name = f"{rng.choice(PREFIXES)} {rng.choice(SUFFIX[category])}"
        while name in used:
            name = f"{rng.choice(PREFIXES)} {rng.choice(SUFFIX[category])}"
        used.add(name)
        plan = rng.choices([p for p, _ in PLANS], weights=[w for _, w in PLANS])[0]
        onboarded = end - timedelta(days=rng.randint(20, 540))
        declining = rng.random() < 0.15
        features = {f: int(rng.random() < {"Starter": 0.35, "Growth": 0.6, "Pro": 0.85}[plan]) for f in FEATURES}

        base_orders, aov = CATEGORIES[category]
        base_orders *= rng.uniform(0.5, 1.8)
        last_active = end
        for d in range(days):
            day = start + timedelta(days=d)
            if day < onboarded:
                continue
            trend = 1 - 0.75 * (d / days) if declining else 1 + 0.15 * (d / days)
            weekend = 1.25 if day.weekday() >= 5 else 1.0
            orders = max(0, int(rng.gauss(base_orders * trend * weekend, base_orders * 0.15)))
            if declining and d > days * 0.8 and rng.random() < 0.5:
                orders = 0
            if orders:
                last_active = day
            gmv = round(orders * aov * rng.uniform(0.85, 1.15), 2)
            repeat = int(orders * rng.uniform(0.3, 0.6))
            campaigns = int(rng.random() < (0.15 if features["sms_campaigns"] or features["whatsapp_campaigns"] else 0.02))
            metrics.append([f"M{i:04d}", day.isoformat(), orders, gmv, orders - repeat, repeat, campaigns])

        merchants.append({
            "merchant_id": f"M{i:04d}", "business_name": name, "category": category,
            "city": rng.choice(CITIES), "plan": plan, "onboarded_on": onboarded.isoformat(),
            "account_manager": rng.choice(managers), "owner_name": fake.name(),
            "owner_email": f"owner{i:04d}@example.in", **features,
            "last_active_on": last_active.isoformat(),
        })

    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "merchants.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(merchants[0]))
        writer.writeheader()
        writer.writerows(merchants)
    with open(out_dir / "daily_metrics.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["merchant_id", "date", "orders", "gmv", "new_customers", "repeat_customers", "campaigns_sent"])
        writer.writerows(metrics)
    print(f"Wrote {len(merchants)} merchants and {len(metrics)} daily rows to {out_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--merchants", type=int, default=60)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 12, 15), help="last day of data")
    args = parser.parse_args()
    generate(args.merchants, args.days, args.seed, Path(__file__).parent, args.end)
