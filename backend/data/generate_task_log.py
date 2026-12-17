"""Generate a fictional task log for the Workflow Miner.

    python data/generate_task_log.py          # writes task_log.csv here

Four weeks of what a merchant-operations team wrote down about their day, in free text with varied
wording, the way people really log work. Merchant names come from merchants.csv. Fixed seed, so the
file is the same every time. Everything is synthetic.
"""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent

# (templates, minutes range, entries per week) for each underlying workflow.
WORKFLOWS = {
    "campaign_review": ([
        "Checked {m}'s {ch} campaign copy before sending",
        "Reviewed promo {ch} for {m}, checked discount and dates",
        "Proofread {m} {ch} offer and fixed the promo code",
        "QC of {m}'s festive {ch} campaign text",
        "Verified discount math in {m}'s {ch} campaign",
        "Went through {m}'s campaign draft line by line",
        "Campaign copy check for {m}: dates, code, opt out",
    ], (10, 30), 18),
    "weekly_report": ([
        "Pulled weekly GMV numbers for the review",
        "Made the weekly merchant report in Excel",
        "Exported orders data and built pivot for weekly report",
        "Prepared GMV by city sheet for the Monday review",
        "Pulled sales report for {m} on request",
        "Updated weekly report deck with last week's GMV",
        "Report: top merchants by GMV for the week",
    ], (30, 90), 7),
    "adoption_follow_up": ([
        "Followed up with {m} about setting up loyalty program",
        "Called {m} to explain WhatsApp campaigns feature",
        "Sent reminder to {m} to switch on feedback forms",
        "Checked which merchants have not activated online store",
        "Messaged {m} about unused features in their plan",
        "Updated feature adoption tracker sheet",
        "Follow up with {m} on loyalty setup, still not activated",
    ], (10, 25), 14),
    "win_back": ([
        "Looked for merchants with falling orders",
        "Called {m}, orders dropped a lot this month",
        "Checked why {m} has had no orders this week",
        "Went through the inactive merchants list",
        "Reached out to {m} about the drop in sales",
        "Pulled list of merchants whose GMV fell",
    ], (15, 40), 6),
    "onboarding_data_entry": ([
        "Typed {m}'s menu into the CRM",
        "Entered price list for {m} in CRM",
        "Copied items and prices from {m}'s invoice into catalogue",
        "Filled onboarding form for {m} from their documents",
        "Keyed in GSTIN and address for new merchant {m}",
        "Data entry: {m} menu items and prices",
    ], (20, 60), 9),
    "merchant_questions": ([
        "Answered {m}'s question about payout date",
        "Replied to {m} about refund timeline",
        "Explained settlement timing to {m}",
        "Answered merchant query on SMS timing rules",
        "Helped {m} with a chargeback question",
        "Replied to {m} asking why payout is on hold",
        "Merchant query: when will refund reach customer",
    ], (5, 20), 22),
    "crm_updates": ([
        "Updated {m}'s phone number in CRM",
        "Changed contact person for {m} in CRM",
        "Fixed {m}'s address in CRM",
    ], (5, 10), 4),
    "business_reviews": ([
        "Prepared quarterly business review deck for {m}",
        "QBR meeting with {m} owner",
        "Planned growth targets with {m} for next quarter",
    ], (60, 120), 2),
    "disputes_with_finance": ([
        "Worked with finance on {m}'s settlement dispute",
        "Negotiated a fee exception for {m} with finance",
        "Escalation call about {m}'s disputed payout",
    ], (30, 60), 2),
    "meetings": ([
        "Team standup",
        "Weekly team meeting",
        "Training session on the new dashboard",
        "1:1 with manager",
    ], (15, 60), 6),
}

PEOPLE = ["Aarav", "Diya", "Kabir", "Meera", "Rohan", "Sana"]
CHANNELS = ["SMS", "WhatsApp", "email"]


def generate(seed: int = 7, start: date = date(2026, 11, 16), weeks: int = 4) -> list[dict]:
    rng = random.Random(seed)
    with open(HERE / "merchants.csv", newline="", encoding="utf-8") as fh:
        merchants = [r["business_name"] for r in csv.DictReader(fh)]
    rows = []
    for w in range(weeks):
        week_start = start + timedelta(weeks=w)
        for _, (templates, (lo, hi), per_week) in WORKFLOWS.items():
            n = max(1, round(rng.gauss(per_week, per_week * 0.15)))
            for _ in range(n):
                day = week_start + timedelta(days=rng.randint(0, 4))
                text = rng.choice(templates).format(m=rng.choice(merchants), ch=rng.choice(CHANNELS))
                rows.append({"date": day.isoformat(), "person": rng.choice(PEOPLE), "task": text,
                             "minutes": rng.randint(lo, hi)})
    rows.sort(key=lambda r: (r["date"], r["person"]))
    return rows


if __name__ == "__main__":
    rows = generate()
    with open(HERE / "task_log.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["date", "person", "task", "minutes"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} tasks to {HERE / 'task_log.csv'}")
