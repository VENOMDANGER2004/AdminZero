"""Saved reports: tested SQL for the questions the team asks most.

They power rules-only mode (no LLM key): a question is matched to a saved report by keywords,
and simple parameters (period, city, category, "top N") are read from the question. Each report
also has a `headline` function that writes its summary from the rows, so the numbers in a
summary always come from the query, never from a model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Callable

from .data import DataInfo, QueryResult

# --------------------------------------------------------------------------- formatting


def inr(value: float | int | None) -> str:
    """Indian digit grouping: 1234567 -> ₹12,34,567."""
    if value is None:
        return "₹0"
    sign = "-" if value < 0 else ""
    whole = str(int(round(abs(value))))
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1]
        whole = f"{head},{tail}"
    return f"{sign}₹{whole}"


def num(value: float | int | None) -> str:
    return inr(value).replace("₹", "")


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.1f}%"


def _period(days: int) -> str:
    return "the last day" if days == 1 else f"the last {days} days"


# --------------------------------------------------------------------------- parameters

_FILTERS = """(:city IS NULL OR m.city = :city) AND (:category IS NULL OR m.category = :category)"""


@dataclass
class Params:
    days: int
    limit: int = 10
    city: str | None = None
    category: str | None = None

    def bind(self, info: DataInfo) -> dict[str, Any]:
        end = info.end
        start = end - timedelta(days=self.days - 1)
        prev_end = start - timedelta(days=1)
        prev_start = prev_end - timedelta(days=self.days - 1)
        return {
            "start": start.isoformat(), "end": end.isoformat(),
            "prev_start": prev_start.isoformat(), "prev_end": prev_end.isoformat(),
            "city": self.city, "category": self.category, "limit": self.limit, "days": self.days,
        }

    def describe(self) -> str:
        parts = [_period(self.days)]
        if self.category:
            parts.append(self.category)
        if self.city:
            parts.append(self.city)
        return ", ".join(parts)


@dataclass
class SavedReport:
    id: str
    title: str
    description: str
    example: str
    sql: str
    keywords: dict[str, int]
    default_days: int = 30
    headline: Callable[[QueryResult, Params, DataInfo], str] = lambda r, p, i: f"{len(r.rows)} rows."
    chart: dict[str, str] | None = None
    compares_periods: bool = False
    uses_limit: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def _rows(result: QueryResult) -> list[dict[str, Any]]:
    return [dict(zip(result.columns, r)) for r in result.rows]


# --------------------------------------------------------------------------- headlines


def _h_summary(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = {row["metric"]: row for row in _rows(r)}
    g, o, a = rows.get("GMV"), rows.get("Orders"), rows.get("Active merchants")
    if not g or g["this_period"] is None:
        return "No sales in this period."
    text = (f"GMV was {inr(g['this_period'])} in {_period(p.days)} ({pct(g['change_pct'])} vs the "
            f"previous {p.days} days), from {num(o['this_period'])} orders ({pct(o['change_pct'])}).")
    if a:
        text += f" {num(a['this_period'])} merchants had orders (previous period: {num(a['previous_period'])})."
    return text


def _h_top(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return "No sales in this period."
    top = rows[0]
    total = sum(x["gmv"] or 0 for x in rows)
    return (f"{top['merchant']} ({top['category']}, {top['city']}) led with {inr(top['gmv'])} GMV in "
            f"{_period(p.days)}. The top {len(rows)} made {inr(total)} together.")


def _h_breakdown(key: str) -> Callable[[QueryResult, Params, DataInfo], str]:
    def headline(r: QueryResult, p: Params, i: DataInfo) -> str:
        rows = _rows(r)
        if not rows:
            return "No sales in this period."
        top, low = rows[0], rows[-1]
        text = f"{top[key]} brought the most GMV in {_period(p.days)}: {inr(top['gmv'])} ({top['share_pct']}% of the total)."
        if len(rows) > 1:
            text += f" {low[key]} brought the least: {inr(low['gmv'])}."
        return text
    return headline


def _h_declining(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return f"No merchant's GMV fell by 30% or more in {_period(p.days)}."
    worst = rows[0]
    return (f"{len(rows)} merchant{'s' if len(rows) != 1 else ''} saw GMV fall by 30% or more in {_period(p.days)} "
            f"compared with the {p.days} days before. The biggest drop: {worst['merchant']} "
            f"({pct(worst['change_pct'])}, account manager {worst['account_manager']}).")


def _h_inactive(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return f"Every merchant had orders in {_period(p.days)}."
    managers = sorted({x["account_manager"] for x in rows})
    return (f"{len(rows)} merchant{'s' if len(rows) != 1 else ''} had no orders in {_period(p.days)}. "
            f"Account managers to follow up: {', '.join(managers)}.")


def _h_adoption(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return "No merchants match."
    features = [c for c in r.columns if c.endswith("_pct")]
    lowest = min(((row["plan"], f, row[f]) for row in rows for f in features), key=lambda x: x[2])
    feature = lowest[1].removesuffix("_pct").replace("_", " ")
    return f"Lowest adoption: {feature} on the {lowest[0]} plan, used by {lowest[2]}% of those merchants."


def _h_trend(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return "No sales in this period."
    best = max(rows, key=lambda x: x["gmv"] or 0)
    worst = min(rows, key=lambda x: x["gmv"] or 0)
    avg = sum(x["gmv"] or 0 for x in rows) / len(rows)
    return (f"Average daily GMV over {_period(p.days)} was {inr(avg)}. Best day: {_fmt(best['date'])} "
            f"({inr(best['gmv'])}); weakest day: {_fmt(worst['date'])} ({inr(worst['gmv'])}).")


def _h_managers(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return "No data."
    top = rows[0]
    return (f"{top['account_manager']} manages the most GMV in {_period(p.days)}: {inr(top['gmv'])} across "
            f"{top['merchants']} merchants.")


def _h_campaigns(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = [x for x in _rows(r) if x["lift_pct"] is not None]
    if not rows:
        return f"No campaigns were sent in {_period(p.days)}."
    best = max(rows, key=lambda x: x["lift_pct"])
    return (f"On days a campaign went out, {best['category']} merchants averaged {best['avg_orders_campaign_days']} "
            f"orders vs {best['avg_orders_other_days']} on other days ({pct(best['lift_pct'])}), the largest difference. "
            "This compares averages only; it does not prove the campaigns caused it.")


def _h_repeat(r: QueryResult, p: Params, i: DataInfo) -> str:
    rows = _rows(r)
    if not rows:
        return "No customers in this period."
    return (f"{rows[0]['category']} has the highest repeat-customer share ({rows[0]['repeat_share_pct']}%) and "
            f"{rows[-1]['category']} the lowest ({rows[-1]['repeat_share_pct']}%) over {_period(p.days)}.")


# --------------------------------------------------------------------------- catalog

SAVED_REPORTS: list[SavedReport] = [
    SavedReport(
        id="business_summary",
        title="Business summary",
        description="GMV, orders, active merchants and customers for a period, compared with the period before.",
        example="How did we do last week?",
        default_days=7,
        compares_periods=True,
        keywords={"summary": 3, "overview": 3, "how did we do": 4, "how are we doing": 4, "performance": 2,
                  "kpi": 3, "total gmv": 3, "total orders": 3, "overall": 2, "compared": 1, "vs": 1,
                  "growth": 2, "weekly report": 3, "gmv": 2, "sales": 2, "revenue": 2, "orders": 1},
        sql=f"""
WITH cur AS (
  SELECT SUM(d.gmv) AS gmv, SUM(d.orders) AS orders, SUM(d.new_customers) AS new_c,
         SUM(d.repeat_customers) AS rep_c, SUM(d.campaigns_sent) AS camp,
         COUNT(DISTINCT CASE WHEN d.orders > 0 THEN d.merchant_id END) AS active
  FROM daily_metrics d JOIN merchants m USING (merchant_id)
  WHERE d.date BETWEEN :start AND :end AND {_FILTERS}),
prev AS (
  SELECT SUM(d.gmv) AS gmv, SUM(d.orders) AS orders, SUM(d.new_customers) AS new_c,
         SUM(d.repeat_customers) AS rep_c, SUM(d.campaigns_sent) AS camp,
         COUNT(DISTINCT CASE WHEN d.orders > 0 THEN d.merchant_id END) AS active
  FROM daily_metrics d JOIN merchants m USING (merchant_id)
  WHERE d.date BETWEEN :prev_start AND :prev_end AND {_FILTERS})
SELECT 'GMV' AS metric, ROUND(cur.gmv) AS this_period, ROUND(prev.gmv) AS previous_period,
       ROUND(100.0 * (cur.gmv - prev.gmv) / NULLIF(prev.gmv, 0), 1) AS change_pct FROM cur, prev
UNION ALL SELECT 'Orders', cur.orders, prev.orders,
       ROUND(100.0 * (cur.orders - prev.orders) / NULLIF(prev.orders, 0), 1) FROM cur, prev
UNION ALL SELECT 'Active merchants', cur.active, prev.active,
       ROUND(100.0 * (cur.active - prev.active) / NULLIF(prev.active, 0), 1) FROM cur, prev
UNION ALL SELECT 'New customers', cur.new_c, prev.new_c,
       ROUND(100.0 * (cur.new_c - prev.new_c) / NULLIF(prev.new_c, 0), 1) FROM cur, prev
UNION ALL SELECT 'Repeat customers', cur.rep_c, prev.rep_c,
       ROUND(100.0 * (cur.rep_c - prev.rep_c) / NULLIF(prev.rep_c, 0), 1) FROM cur, prev
UNION ALL SELECT 'Campaigns sent', cur.camp, prev.camp,
       ROUND(100.0 * (cur.camp - prev.camp) / NULLIF(prev.camp, 0), 1) FROM cur, prev""",
        headline=_h_summary,
    ),
    SavedReport(
        id="top_merchants",
        title="Top merchants by GMV",
        description="The merchants with the highest GMV in a period.",
        example="Top 10 merchants by GMV this month",
        uses_limit=True,
        keywords={"top": 3, "best": 2, "highest": 2, "biggest": 2, "leading": 2, "leaderboard": 3,
                  "ranking": 2, "rank": 2, "most gmv": 2, "most sales": 2, "merchants": 1},
        sql=f"""
SELECT m.business_name AS merchant, m.category, m.city, SUM(d.orders) AS orders, ROUND(SUM(d.gmv)) AS gmv
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY m.merchant_id
ORDER BY gmv DESC
LIMIT :limit""",
        headline=_h_top,
        chart={"label": "merchant", "value": "gmv"},
    ),
    SavedReport(
        id="gmv_by_category",
        title="GMV by category",
        description="GMV, orders and average order value for each business category.",
        example="GMV by category last 30 days",
        keywords={"category": 3, "categories": 3, "segment": 2, "vertical": 2, "by type": 2,
                  "average order value": 2, "aov": 2},
        sql=f"""
SELECT m.category, COUNT(DISTINCT m.merchant_id) AS merchants, SUM(d.orders) AS orders, ROUND(SUM(d.gmv)) AS gmv,
       ROUND(SUM(d.gmv) / NULLIF(SUM(d.orders), 0)) AS avg_order_value,
       ROUND(100.0 * SUM(d.gmv) / (SELECT SUM(d2.gmv) FROM daily_metrics d2 JOIN merchants m2 USING (merchant_id)
             WHERE d2.date BETWEEN :start AND :end AND (:city IS NULL OR m2.city = :city)
             AND (:category IS NULL OR m2.category = :category)), 1) AS share_pct
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY m.category
ORDER BY gmv DESC""",
        headline=_h_breakdown("category"),
        chart={"label": "category", "value": "gmv"},
    ),
    SavedReport(
        id="gmv_by_city",
        title="GMV by city",
        description="GMV, orders and merchant count for each city.",
        example="Which city has the most GMV?",
        keywords={"city": 3, "cities": 3, "location": 2, "region": 2, "where": 1, "geography": 2},
        sql=f"""
SELECT m.city, COUNT(DISTINCT m.merchant_id) AS merchants, SUM(d.orders) AS orders, ROUND(SUM(d.gmv)) AS gmv,
       ROUND(100.0 * SUM(d.gmv) / (SELECT SUM(d2.gmv) FROM daily_metrics d2 JOIN merchants m2 USING (merchant_id)
             WHERE d2.date BETWEEN :start AND :end AND (:city IS NULL OR m2.city = :city)
             AND (:category IS NULL OR m2.category = :category)), 1) AS share_pct
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY m.city
ORDER BY gmv DESC""",
        headline=_h_breakdown("city"),
        chart={"label": "city", "value": "gmv"},
    ),
    SavedReport(
        id="declining_merchants",
        title="Merchants with falling GMV",
        description="Merchants whose GMV fell by 30% or more compared with the period before.",
        example="Which merchants are declining?",
        default_days=14,
        compares_periods=True,
        uses_limit=True,
        keywords={"declin": 4, "drop": 3, "fall": 3, "falling": 3, "fell": 3, "down": 2, "decrease": 3,
                  "churn": 3, "at risk": 4, "at-risk": 4, "losing": 2, "worse": 2, "slowing": 2},
        sql=f"""
WITH cur AS (SELECT merchant_id, SUM(gmv) AS gmv FROM daily_metrics
             WHERE date BETWEEN :start AND :end GROUP BY merchant_id),
prev AS (SELECT merchant_id, SUM(gmv) AS gmv FROM daily_metrics
         WHERE date BETWEEN :prev_start AND :prev_end GROUP BY merchant_id)
SELECT m.business_name AS merchant, m.category, m.city, m.account_manager,
       ROUND(prev.gmv) AS previous_gmv, ROUND(COALESCE(cur.gmv, 0)) AS current_gmv,
       ROUND(100.0 * (COALESCE(cur.gmv, 0) - prev.gmv) / prev.gmv, 1) AS change_pct
FROM prev JOIN merchants m USING (merchant_id) LEFT JOIN cur USING (merchant_id)
WHERE prev.gmv > 0 AND COALESCE(cur.gmv, 0) <= 0.7 * prev.gmv AND {_FILTERS}
ORDER BY change_pct ASC
LIMIT :limit""",
        headline=_h_declining,
        extra={"limit": 50},
    ),
    SavedReport(
        id="inactive_merchants",
        title="Merchants with no orders",
        description="Merchants with no orders at all in a period, with the date of their last order.",
        example="Which merchants had no orders this week?",
        default_days=7,
        keywords={"no orders": 5, "zero orders": 5, "inactive": 4, "dormant": 4, "not active": 4,
                  "silent": 2, "stopped": 3, "no sales": 4, "haven't ordered": 4, "idle": 3},
        sql=f"""
SELECT m.business_name AS merchant, m.category, m.city, m.plan, m.account_manager,
       MAX(CASE WHEN d.orders > 0 THEN d.date END) AS last_order_date,
       CAST(julianday(:end) - julianday(MAX(CASE WHEN d.orders > 0 THEN d.date END)) AS INTEGER) AS days_since_last_order
FROM merchants m LEFT JOIN daily_metrics d ON d.merchant_id = m.merchant_id AND d.date <= :end
WHERE {_FILTERS}
GROUP BY m.merchant_id
HAVING last_order_date IS NULL OR last_order_date < :start
ORDER BY last_order_date""",
        headline=_h_inactive,
    ),
    SavedReport(
        id="feature_adoption",
        title="Feature adoption by plan",
        description="Share of merchants on each plan that use each product feature.",
        example="Feature adoption by plan",
        keywords={"adoption": 5, "adopt": 4, "feature": 3, "features": 3, "loyalty": 3, "online store": 3,
                  "feedback": 3, "usage": 2, "using": 1, "plan": 2, "plans": 2},
        sql=f"""
SELECT m.plan, COUNT(*) AS merchants,
       ROUND(100.0 * AVG(m.loyalty_program), 1) AS loyalty_program_pct,
       ROUND(100.0 * AVG(m.sms_campaigns), 1) AS sms_campaigns_pct,
       ROUND(100.0 * AVG(m.whatsapp_campaigns), 1) AS whatsapp_campaigns_pct,
       ROUND(100.0 * AVG(m.feedback_forms), 1) AS feedback_forms_pct,
       ROUND(100.0 * AVG(m.online_store), 1) AS online_store_pct
FROM merchants m
WHERE {_FILTERS}
GROUP BY m.plan
ORDER BY CASE m.plan WHEN 'Starter' THEN 1 WHEN 'Growth' THEN 2 WHEN 'Pro' THEN 3 ELSE 4 END""",
        headline=_h_adoption,
    ),
    SavedReport(
        id="daily_trend",
        title="Daily GMV trend",
        description="GMV, orders and active merchants for each day of a period.",
        example="Daily GMV trend for the last 30 days",
        keywords={"trend": 4, "daily": 3, "per day": 3, "each day": 3, "day by day": 3, "over time": 3,
                  "timeline": 2, "chart": 1},
        sql=f"""
SELECT d.date, SUM(d.orders) AS orders, ROUND(SUM(d.gmv)) AS gmv,
       COUNT(DISTINCT CASE WHEN d.orders > 0 THEN d.merchant_id END) AS active_merchants
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY d.date
ORDER BY d.date""",
        headline=_h_trend,
        chart={"label": "date", "value": "gmv"},
    ),
    SavedReport(
        id="account_managers",
        title="Account manager portfolios",
        description="Merchants, active merchants, orders and GMV for each account manager.",
        example="GMV by account manager",
        keywords={"account manager": 5, "manager": 3, "portfolio": 3, "team member": 2},
        sql=f"""
SELECT m.account_manager, COUNT(DISTINCT m.merchant_id) AS merchants,
       COUNT(DISTINCT CASE WHEN d.orders > 0 THEN d.merchant_id END) AS active_merchants,
       COALESCE(SUM(d.orders), 0) AS orders, ROUND(COALESCE(SUM(d.gmv), 0)) AS gmv
FROM merchants m LEFT JOIN daily_metrics d ON d.merchant_id = m.merchant_id AND d.date BETWEEN :start AND :end
WHERE {_FILTERS}
GROUP BY m.account_manager
ORDER BY gmv DESC""",
        headline=_h_managers,
        chart={"label": "account_manager", "value": "gmv"},
    ),
    SavedReport(
        id="campaign_days",
        title="Orders on campaign days",
        description="Average orders per merchant on days a campaign went out vs other days, by category.",
        example="Do campaigns increase orders?",
        keywords={"campaign": 4, "campaigns": 4, "marketing": 2, "promotion": 2, "sms": 2, "whatsapp": 2,
                  "lift": 3, "impact": 2, "effect": 2, "work": 1},
        sql=f"""
SELECT m.category,
       SUM(d.campaigns_sent) AS campaigns,
       ROUND(AVG(CASE WHEN d.campaigns_sent > 0 THEN d.orders END), 1) AS avg_orders_campaign_days,
       ROUND(AVG(CASE WHEN d.campaigns_sent = 0 THEN d.orders END), 1) AS avg_orders_other_days,
       ROUND(100.0 * (AVG(CASE WHEN d.campaigns_sent > 0 THEN d.orders END)
             - AVG(CASE WHEN d.campaigns_sent = 0 THEN d.orders END))
             / NULLIF(AVG(CASE WHEN d.campaigns_sent = 0 THEN d.orders END), 0), 1) AS lift_pct
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY m.category
ORDER BY lift_pct DESC""",
        headline=_h_campaigns,
        default_days=90,
    ),
    SavedReport(
        id="repeat_customers",
        title="Repeat customers by category",
        description="New and repeat customers, and the repeat share, for each category.",
        example="Which categories have the most repeat customers?",
        keywords={"repeat": 5, "returning": 4, "retention": 3, "loyal customers": 3, "new customers": 3,
                  "customers": 1, "come back": 3},
        sql=f"""
SELECT m.category, SUM(d.new_customers) AS new_customers, SUM(d.repeat_customers) AS repeat_customers,
       ROUND(100.0 * SUM(d.repeat_customers) / NULLIF(SUM(d.new_customers) + SUM(d.repeat_customers), 0), 1)
         AS repeat_share_pct
FROM daily_metrics d JOIN merchants m USING (merchant_id)
WHERE d.date BETWEEN :start AND :end AND {_FILTERS}
GROUP BY m.category
ORDER BY repeat_share_pct DESC""",
        headline=_h_repeat,
        chart={"label": "category", "value": "repeat_share_pct"},
    ),
]

REPORTS_BY_ID = {r.id: r for r in SAVED_REPORTS}

# --------------------------------------------------------------------------- matching

_CITY_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "calcutta": "Kolkata", "new delhi": "Delhi",
                 "cochin": "Kochi"}
_CATEGORY_ALIASES = {"restaurants": "Restaurant", "cafes": "Cafe", "coffee": "Cafe", "boutiques": "Fashion",
                     "clothing": "Fashion", "groceries": "Grocery", "kirana": "Grocery", "salons": "Salon",
                     "beauty": "Salon", "gyms": "Fitness", "gym": "Fitness", "yoga": "Fitness",
                     "bakeries": "Bakery", "bakers": "Bakery", "electronic": "Electronics", "mobile": "Electronics"}
_WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                 "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20}


def _word(term: str, text: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(term)}(?![a-z])", text) is not None


def extract_params(question: str, report: SavedReport, info: DataInfo) -> tuple[Params, list[str]]:
    q = f" {question.lower()} "
    notes: list[str] = []
    days = report.default_days

    m = re.search(r"\b(?:last|past|previous)\s+(\d{1,3}|\w+)\s+(day|week|month)s?\b", q)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else _WORD_NUMBERS.get(m.group(1), 0)
        if n:
            days = n * {"day": 1, "week": 7, "month": 30}[m.group(2)]
    elif re.search(r"\b(yesterday|today)\b", q):
        days = 1
    elif re.search(r"\b(last|this|past|previous) week\b|\bweekly\b|\bweek\b", q):
        days = 7
    elif re.search(r"\bfortnight\b", q):
        days = 14
    elif re.search(r"\b(last|this|past|previous) month\b|\bmonthly\b|\bmonth\b", q):
        days = 30
    elif re.search(r"\bquarter\b|\bquarterly\b", q):
        days = 90

    available = (info.end - info.start).days + 1
    max_days = available // 2 if report.compares_periods else available
    if days > max_days:
        notes.append(f"The data covers {available} days, so the period was shortened to {max_days} days"
                     + (" to leave room for the comparison period." if report.compares_periods else "."))
        days = max_days
    days = max(1, days)

    limit = report.extra.get("limit", 10)
    m = re.search(r"\b(?:top|bottom|first)\s+(\d{1,3}|\w+)\b", q)
    if m and report.uses_limit:
        n = int(m.group(1)) if m.group(1).isdigit() else _WORD_NUMBERS.get(m.group(1), 0)
        if n:
            limit = max(1, min(n, 50))

    city = next((c for c in info.cities if _word(c.lower(), q)), None)
    city = city or next((v for k, v in _CITY_ALIASES.items() if _word(k, q)), None)
    category = next((c for c in info.categories if _word(c.lower(), q)), None)
    category = category or next((v for k, v in _CATEGORY_ALIASES.items() if _word(k, q)), None)
    if category and category not in info.categories:
        category = None

    return Params(days=days, limit=limit, city=city, category=category), notes


def match_report(question: str) -> tuple[SavedReport | None, int]:
    """Best saved report for a question by keyword score. Returns (None, 0) when nothing matches."""
    cleaned = re.sub(r"[^a-z0-9%' -]", " ", question.lower())
    q = " " + re.sub(r"\s+", " ", cleaned) + " "
    best, best_score = None, 0
    for report in SAVED_REPORTS:
        # Keywords match at the start of a word, so "declin" catches declining/decline and "fall" catches falling.
        score = sum(w for kw, w in report.keywords.items() if re.search(rf"(?<![a-z0-9]){re.escape(kw)}", q))
        if score > best_score:
            best, best_score = report, score
    return (best, best_score) if best_score >= 2 else (None, 0)


def period_note(params: Params, report: SavedReport, info: DataInfo) -> str:
    b = params.bind(info)
    text = f"{_fmt(b['start'])} to {_fmt(b['end'])}"
    if report.compares_periods:
        text += f", compared with {_fmt(b['prev_start'])} to {_fmt(b['prev_end'])}"
    return text


def _fmt(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d %b %Y")
