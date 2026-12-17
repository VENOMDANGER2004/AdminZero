"""Win-back Agent: the model, its explanations, the plan with fake LLMs, checks and API."""

import math

import pytest
from fastapi.testclient import TestClient

from app.agents.merchant_data import MerchantData
from app.agents.win_back import WinBackAgent
from app.agents.win_back.model import FEATURE_NAMES, _solve, auc, build_dataset, features_at, fit, label_at, train
from app.agents.win_back.rules import ACTIONS, band, check_message, driver_text
from app.llm import LLMError, LLMResponse


@pytest.fixture(scope="module")
def data():
    return MerchantData()


@pytest.fixture(scope="module")
def model(data):
    return train(data)


class Off:
    enabled = False
    model = None


class FakeLLM:
    enabled = True
    model = "fake"

    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    def chat_json(self, system, user, temperature=0.2):
        self.calls.append(user)
        if self.error:
            raise self.error
        return LLMResponse(self.data, 400, 150)


def test_solve_and_auc():
    assert [round(v, 6) for v in _solve([[2, 1], [1, 3]], [3, 5])] == [0.8, 1.4]
    assert auc([0.9, 0.8, 0.1], [1, 0, 0]) == 1.0
    assert auc([0.1, 0.9], [1, 0]) == 0.0
    assert auc([0.5], [1]) is None


def test_fit_recovers_a_simple_rule():
    xs = [[i / 10] for i in range(-20, 21)]
    ys = [1 if x[0] > 0 else 0 for x in xs]
    m = fit(xs, ys, l2=0.1)
    assert m.predict([1.5]) > 0.9 and m.predict([-1.5]) < 0.1


def test_features_use_only_past_data(data):
    m = data.all()[0]
    t = data.start.fromordinal(data.end.toordinal() - 30)
    x = features_at(m, t)
    if x:
        later = list(m.days)
        m.days = [d for d in m.days if d.date <= t]
        try:
            assert features_at(m, t) == x
        finally:
            m.days = later
    assert len(features_at(data.all()[1], data.end) or FEATURE_NAMES) == len(FEATURE_NAMES)


def test_dataset_labels_look_ahead(data):
    rows = build_dataset(data)
    assert len(rows) > 300 and 0 < sum(y for _, _, y in rows) < len(rows)
    assert all(t <= data.end.fromordinal(data.end.toordinal() - 28) for t, _, _ in rows)


def test_model_is_tested_on_later_dates_and_beats_chance(model):
    met = model.metrics
    assert met["test_examples"] > 100 and met["test_positives"] > 5
    assert met["test_auc"] >= 0.8
    assert met["train_dates"].split(" to ")[1] < met["test_dates"].split(" to ")[0]


def test_falling_gmv_raises_risk(model):
    w = dict(zip(FEATURE_NAMES, model.weights[1:]))
    assert w["gmv_change_14d"] < 0 and w["trend_28d"] < 0


def test_explanations_add_up_to_the_log_odds(model, data):
    m = data.all()[2]
    x = features_at(m, data.end)
    p = model.predict(x)
    logit = model.weights[0] + sum(c["contribution"] for c in model.explain(x))
    assert abs(1 / (1 + math.exp(-logit)) - p) < 0.01


def test_declining_merchants_rank_first(data, model):
    agent = WinBackAgent(Off(), data, model)
    scored = agent.score_all()
    top = scored[:5]
    for s in top:
        m = data.get(s["merchant_id"])
        assert s["band"] == "high"
        assert m.gmv(data.end, 14) < m.gmv(data.end.fromordinal(data.end.toordinal() - 14), 14)
    assert scored[-1]["band"] == "low"


def test_driver_text():
    assert driver_text("gmv_change_14d", -0.62) == "GMV fell 62% in the last 14 days vs the 14 before"
    assert driver_text("zero_order_days_14d", 0.5) == "No orders on 7 of the last 14 days"
    assert driver_text("trend_28d", -1.5).startswith("Daily GMV has been falling steeply")
    assert band(0.7) == "high" and band(0.3) == "medium" and band(0.05) == "low"


def test_message_checks(data):
    m = data.all()[0]
    bad = {c["name"]: c["status"] for c in check_message("Hi, your churn risk is high, get 20% off!", m)}
    assert bad["No invented offers or prices"] == "fail" and bad["Does not mention churn scores"] == "fail"


def test_rules_only_plan(data, model):
    agent = WinBackAgent(Off(), data, model)
    mid = agent.score_all()[0]["merchant_id"]
    r = agent.plan(mid)
    assert r["written_by"] == "template" and r["actions"][0] == "am_call"
    assert all(c["status"] == "pass" for c in r["checks"])
    assert "{first_name}" not in r["message"]


def test_llm_plan_keeps_only_playbook_actions(data, model):
    fake = FakeLLM({"actions": ["am_call", "give_50_percent_discount", "health_check"],
                    "talking_points": ["Orders stopped on most days."],
                    "message": "Hi {first_name}, checking in on how things are going. Can we talk? Rushil"})
    agent = WinBackAgent(fake, data, model)
    mid = agent.score_all()[0]["merchant_id"]
    r = agent.plan(mid)
    assert r["actions"] == ["am_call", "health_check"] and r["written_by"] == "llm"
    m = data.get(mid)
    assert m.owner_name not in fake.calls[0] and m.owner_email not in fake.calls[0]
    assert r["message"].startswith(f"Hi {m.first_name},")


def test_llm_error_falls_back(data, model):
    agent = WinBackAgent(FakeLLM(error=LLMError("LLM call failed: APITimeoutError")), data, model)
    r = agent.plan(agent.score_all()[0]["merchant_id"])
    assert r["llm_failed"] and r["written_by"] == "template"


def test_api(tmp_path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(llm_api_key="", database_path=str(tmp_path / "t.db"),
                              report_db_path=str(tmp_path / "r.db")))
    with TestClient(app) as client:
        r = client.get("/api/agents/win-back-agent/at-risk?band=high").json()
        assert r["counts"]["high"] >= 3 and all(m["band"] == "high" for m in r["merchants"])
        assert len(r["model"]["coefficients"]) == len(FEATURE_NAMES)
        assert len(r["merchants"][0]["drivers"]) == 3
        p = client.post("/api/agents/win-back-agent/plan", json={"merchant_id": r["merchants"][0]["merchant_id"]}).json()
        assert p["actions"][0]["id"] in ACTIONS and p["message"]
        assert client.post("/api/agents/win-back-agent/plan", json={"merchant_id": "M9999"}).status_code == 404
