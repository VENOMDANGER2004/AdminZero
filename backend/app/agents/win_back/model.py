"""Churn-risk model for the Win-back Agent, in plain Python (no numpy, so it deploys anywhere).

Training data comes from the merchant history itself. For many as-of dates t, each merchant's features
are computed from the 28 days up to t, and the label says whether its GMV over the next 28 days fell
to under 60% of the last 28 days. The model is an L2-regularised logistic regression fitted with
Newton's method (IRLS). It is trained on the earlier as-of dates and tested on the later ones, so the
test score is honest about predicting the future.

Explanations: for a linear model, the SHAP value of a feature is exactly its weight times how far the
merchant's (standardised) value is from the average. `explain` returns those contributions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..merchant_data import FEATURES, Merchant, MerchantData

FEATURE_NAMES = [
    "gmv_change_14d",
    "trend_28d",
    "days_since_last_order",
    "zero_order_days_14d",
    "repeat_share_28d",
    "campaigns_28d",
    "features_adopted",
    "tenure_years",
]

FEATURE_LABELS = {
    "gmv_change_14d": "GMV change, last 14 days",
    "trend_28d": "GMV trend, last 28 days",
    "days_since_last_order": "Days since last order",
    "zero_order_days_14d": "Days with no orders",
    "repeat_share_28d": "Repeat-customer share",
    "campaigns_28d": "Campaigns sent",
    "features_adopted": "Features in use",
    "tenure_years": "Time with us",
}

HORIZON_DAYS = 28
DROP_THRESHOLD = 0.6  # churn signal: next 28 days' GMV under 60% of the last 28 days
MIN_HISTORY_DAYS = 28
L2 = 1.0


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def features_at(m: Merchant, t: date) -> list[float] | None:
    """Feature vector for merchant m using only data up to and including day t."""
    if (t - m.onboarded_on).days < MIN_HISTORY_DAYS:
        return None
    last28 = m.window(t, 28)
    if len(last28) < 20:
        return None
    gmv14 = m.gmv(t, 14)
    prev14 = m.gmv(t - timedelta(days=14), 14)
    gmv_change = _clip(gmv14 / prev14 - 1, -1.0, 1.5) if prev14 > 0 else 0.0

    ys = [d.gmv for d in last28]
    n = len(ys)
    mean_y = sum(ys) / n
    xs = list(range(n))
    mean_x = sum(xs) / n
    var_x = sum((x - mean_x) ** 2 for x in xs) or 1.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / var_x
    trend = _clip(slope * n / mean_y, -2.0, 2.0) if mean_y > 0 else -1.0

    last = m.last_order_on(t)
    days_since = min(30, (t - last).days) if last else 30
    window14 = m.window(t, 14)
    zero_days = sum(1 for d in window14 if d.orders == 0) / max(1, len(window14))
    orders28 = sum(d.orders for d in last28)
    repeat_share = sum(d.repeat_customers for d in last28) / orders28 if orders28 else 0.0
    campaigns = min(10, sum(d.campaigns_sent for d in last28))
    adopted = sum(1 for f in FEATURES if m.features.get(f))
    tenure = min((t - m.onboarded_on).days, 730) / 365
    return [gmv_change, trend, float(days_since), zero_days, repeat_share, float(campaigns), float(adopted), tenure]


def label_at(m: Merchant, t: date) -> int | None:
    last = m.gmv(t, HORIZON_DAYS)
    nxt = m.gmv(t + timedelta(days=HORIZON_DAYS), HORIZON_DAYS)
    if last <= 0:
        return None
    return int(nxt < DROP_THRESHOLD * last)


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (the systems here are 9 x 9)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        if abs(m[col][col]) < 1e-12:
            continue
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))
        x[r] = s / m[r][r] if abs(m[r][r]) > 1e-12 else 0.0
    return x


def auc(scores: list[float], labels: list[int]) -> float | None:
    """Area under the ROC curve (probability a random positive outranks a random negative)."""
    pos = [s for s, y in zip(scores, labels) if y == 1]
    neg = [s for s, y in zip(scores, labels) if y == 0]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in pos for q in neg)
    return round(wins / (len(pos) * len(neg)), 3)


@dataclass
class ChurnModel:
    means: list[float]
    stds: list[float]
    weights: list[float]  # weights[0] is the intercept
    metrics: dict = field(default_factory=dict)

    def _z(self, x: list[float]) -> list[float]:
        return [(v - mu) / sd for v, mu, sd in zip(x, self.means, self.stds)]

    def predict(self, x: list[float]) -> float:
        z = self._z(x)
        return _sigmoid(self.weights[0] + sum(w * v for w, v in zip(self.weights[1:], z)))

    def explain(self, x: list[float]) -> list[dict]:
        """Each feature's contribution to the log-odds of churn, relative to the average merchant."""
        z = self._z(x)
        out = [{"feature": name, "label": FEATURE_LABELS[name], "value": round(v, 3),
                "contribution": round(w * zz, 3)}
               for name, v, w, zz in zip(FEATURE_NAMES, x, self.weights[1:], z)]
        return sorted(out, key=lambda d: -d["contribution"])

    def coefficients(self) -> list[dict]:
        return [{"feature": n, "label": FEATURE_LABELS[n], "weight": round(w, 3)}
                for n, w in zip(FEATURE_NAMES, self.weights[1:])]


def build_dataset(data: MerchantData, step_days: int = 3) -> list[tuple[date, list[float], int]]:
    rows = []
    t = data.start + timedelta(days=MIN_HISTORY_DAYS - 1)
    last_t = data.end - timedelta(days=HORIZON_DAYS)
    while t <= last_t:
        for m in data.all():
            x = features_at(m, t)
            y = label_at(m, t) if x else None
            if x is not None and y is not None:
                rows.append((t, x, y))
        t += timedelta(days=step_days)
    return rows


def fit(xs: list[list[float]], ys: list[int], l2: float = L2, iterations: int = 30) -> ChurnModel:
    k = len(xs[0])
    means = [sum(r[j] for r in xs) / len(xs) for j in range(k)]
    stds = [math.sqrt(sum((r[j] - means[j]) ** 2 for r in xs) / len(xs)) or 1.0 for j in range(k)]
    zs = [[1.0] + [(r[j] - means[j]) / stds[j] for j in range(k)] for r in xs]
    w = [0.0] * (k + 1)
    for _ in range(iterations):
        grad = [0.0] * (k + 1)
        hess = [[0.0] * (k + 1) for _ in range(k + 1)]
        for z, y in zip(zs, ys):
            p = _sigmoid(sum(a * b for a, b in zip(w, z)))
            err, s = p - y, p * (1 - p)
            for i in range(k + 1):
                grad[i] += err * z[i]
                zi = s * z[i]
                row = hess[i]
                for j in range(i, k + 1):
                    row[j] += zi * z[j]
        for i in range(k + 1):
            for j in range(i):
                hess[i][j] = hess[j][i]
        for i in range(1, k + 1):  # no penalty on the intercept
            grad[i] += l2 * w[i]
            hess[i][i] += l2
        step = _solve(hess, grad)
        w = [a - b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-6:
            break
    return ChurnModel(means, stds, w)


def train(data: MerchantData) -> ChurnModel:
    rows = build_dataset(data)
    dates = sorted({t for t, _, _ in rows})
    cut = dates[int(len(dates) * 0.65)]
    train_rows = [r for r in rows if r[0] < cut]
    test_rows = [r for r in rows if r[0] >= cut]
    model = fit([x for _, x, _ in train_rows], [y for _, _, y in train_rows])
    test_scores = [model.predict(x) for _, x, _ in test_rows]
    test_labels = [y for _, _, y in test_rows]
    k = max(1, sum(test_labels))
    ranked = sorted(zip(test_scores, test_labels), key=lambda p: -p[0])[:k]
    model.metrics = {
        "train_examples": len(train_rows),
        "train_positives": sum(y for _, _, y in train_rows),
        "test_examples": len(test_rows),
        "test_positives": sum(test_labels),
        "test_auc": auc(test_scores, test_labels),
        "test_precision_at_k": round(sum(y for _, y in ranked) / k, 3),
        "train_dates": f"{dates[0].isoformat()} to {train_rows[-1][0].isoformat()}" if train_rows else "",
        "test_dates": f"{cut.isoformat()} to {dates[-1].isoformat()}",
        "label": f"GMV in the next {HORIZON_DAYS} days under {int(DROP_THRESHOLD * 100)}% of the last {HORIZON_DAYS}",
    }
    # Refit on everything for scoring today; the test metrics above stay honest.
    final = fit([x for _, x, _ in rows], [y for _, _, y in rows])
    final.metrics = model.metrics
    return final
