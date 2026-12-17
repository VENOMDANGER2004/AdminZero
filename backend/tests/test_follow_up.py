"""Adoption & Follow-up Agent: candidate rules, draft checks, LLM drafting with fakes, approval and API."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.agents.follow_up import FollowUpAgent
from app.agents.follow_up.rules import (
    PLAN_FEATURES,
    check_draft,
    find_candidates,
    template_draft,
    unused_features,
    verdict,
)
from app.agents.merchant_data import MerchantData
from app.llm import LLMError, LLMResponse


@pytest.fixture(scope="module")
def data():
    return MerchantData()


class FakeLLM:
    enabled = True
    model = "fake"

    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    def chat_json(self, system, user, temperature=0.2):
        self.calls.append(user)
        if self.error:
            raise self.error
        return LLMResponse(self.data, 300, 200)


class Off:
    enabled = False
    model = None


def test_unused_features_only_counts_what_the_plan_includes(data):
    for m in data.all():
        for f in unused_features(m):
            assert f in PLAN_FEATURES[m.plan] and not m.features[f]


def test_candidates_skip_new_and_inactive_merchants(data):
    m = data.all()[0]
    original = (m.onboarded_on, list(m.days))
    try:
        m.onboarded_on = data.end - timedelta(days=3)
        sel = find_candidates(data, data.end, limit=100)
        assert m.merchant_id not in [c.merchant.merchant_id for c in sel.candidates]
        if unused_features(m):
            assert sel.skipped_new >= 1
        m.onboarded_on = original[0]
        m.days = [d for d in m.days if d.date < data.end - timedelta(days=20)]
        sel = find_candidates(data, data.end, limit=100)
        assert m.merchant_id not in [c.merchant.merchant_id for c in sel.candidates]
    finally:
        m.onboarded_on, m.days = original


def test_filters_and_limit(data):
    sel = find_candidates(data, data.end, feature="loyalty_program", limit=3)
    assert len(sel.candidates) <= 3
    assert all(c.feature == "loyalty_program" for c in sel.candidates)
    gmvs = [c.gmv_30d for c in sel.candidates]
    assert gmvs == sorted(gmvs, reverse=True)


def test_template_drafts_pass_their_own_checks(data):
    sel = find_candidates(data, data.end, limit=20)
    for c in sel.candidates:
        for channel in ("whatsapp", "email"):
            subject, body = template_draft(c, channel)
            checks = check_draft(body, subject, channel, c.feature, c.merchant)
            assert verdict(checks) == "ready", [x for x in checks if x["status"] != "pass"]


@pytest.mark.parametrize("bad, check", [
    ("Get 20% off when you turn on the loyalty program!", "No invented offers or prices"),
    ("Turn on the loyalty program for just Rs. 99", "No invented offers or prices"),
    ("Last chance to use your loyalty program", "No pressure or false urgency"),
    ("Hello, please look at your dashboard soon.", "Mentions the feature"),
])
def test_draft_checks_catch_problems(data, bad, check):
    c = find_candidates(data, data.end, feature="loyalty_program", limit=1).candidates[0]
    checks = {x["name"]: x for x in check_draft(bad, None, "whatsapp", "loyalty_program", c.merchant)}
    assert checks[check]["status"] == "fail"


def test_too_long_for_whatsapp_fails(data):
    c = find_candidates(data, data.end, feature="loyalty_program", limit=1).candidates[0]
    msg = "Hi {first_name}, loyalty program. " + "x" * 1100
    checks = {x["name"]: x for x in check_draft(msg, None, "whatsapp", "loyalty_program", c.merchant)}
    assert checks["Fits the channel"]["status"] == "fail"


def test_rules_only_run_uses_templates(data):
    r = FollowUpAgent(Off(), data).run(limit=3)
    assert len(r["drafts"]) == 3 and not r["llm_used"]
    for d in r["drafts"]:
        assert d["written_by"] == "template" and "{first_name}" not in d["message"]
        assert d["verdict"] == "ready"


def test_llm_drafts_are_checked_and_name_filled_in(data):
    agent = FollowUpAgent(Off(), data)
    cands = find_candidates(data, data.end, limit=2).candidates
    drafts = []
    for i, c in enumerate(cands):
        am = c.merchant.account_manager.split()[0]
        msg = (f"Hi {{first_name}}, your plan includes WhatsApp campaigns and loyalty program and online store "
               f"and feedback forms and SMS campaigns. Shall I set it up with you? {am}")
        if i == 1:
            msg = "Hi {first_name}, get 50% off if you turn on everything today! " + am
        drafts.append({"merchant_id": c.merchant.merchant_id, "subject": None, "message": msg})
    fake = FakeLLM({"drafts": drafts})
    agent.llm = fake
    r = agent.run(limit=2)
    assert r["llm_used"] and r["tokens_in"] == 300 and len(fake.calls) == 1
    # PII stays out of the prompt: no owner names or emails
    for c in cands:
        assert c.merchant.owner_name not in fake.calls[0] and c.merchant.owner_email not in fake.calls[0]
    first, second = r["drafts"]
    assert first["written_by"] == "llm" and first["verdict"] == "ready"
    assert first["message"].startswith(f"Hi {cands[0].merchant.first_name},")
    assert second["verdict"] == "needs_edits"


def test_llm_missing_draft_falls_back_to_template(data):
    cands = find_candidates(data, data.end, limit=2).candidates
    agent = FollowUpAgent(FakeLLM({"drafts": [{"merchant_id": cands[0].merchant.merchant_id,
                                               "message": "Hi {first_name}, loyalty program?"}]}), data)
    r = agent.run(limit=2)
    assert [d["written_by"] for d in r["drafts"]] == ["llm", "template"]
    assert any("skipped 1" in n for n in r["notes"])


def test_llm_error_falls_back_to_templates(data):
    r = FollowUpAgent(FakeLLM(error=LLMError("LLM call failed: RateLimitError")), data).run(limit=2)
    assert r["llm_failed"] and all(d["written_by"] == "template" for d in r["drafts"])


def test_decide_rechecks_everything(data):
    agent = FollowUpAgent(Off(), data)
    d = agent.run(limit=1)["drafts"][0]
    ok = agent.decide(d["merchant_id"], d["feature"], "whatsapp", None, d["message"], "approve")
    assert ok["status"] == "queued"
    bad = agent.decide(d["merchant_id"], d["feature"], "whatsapp", None, d["message"] + " Get 10% off!", "approve")
    assert bad["status"] == "blocked" and "Fix these" in bad["detail"]
    rej = agent.decide(d["merchant_id"], d["feature"], "whatsapp", None, d["message"], "reject")
    assert rej["status"] == "rejected"
    m = data.get(d["merchant_id"])
    adopted = next(f for f, on in m.features.items() if on) if any(m.features.values()) else None
    if adopted:
        assert agent.decide(m.merchant_id, adopted, "whatsapp", None, d["message"], "approve")["status"] == "blocked"
    assert agent.decide("M9999", d["feature"], "whatsapp", None, d["message"], "approve")["status"] == "blocked"


def test_api_run_decide_and_outbox(tmp_path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(llm_api_key="", database_path=str(tmp_path / "t.db"),
                              report_db_path=str(tmp_path / "r.db")))
    with TestClient(app) as client:
        opts = client.get("/api/agents/follow-up-agent/options").json()
        assert opts["as_of"] == "2026-12-15" and len(opts["adoption"]) == 5
        r = client.post("/api/agents/follow-up-agent/run", json={"limit": 2, "channel": "email"}).json()
        assert len(r["drafts"]) == 2 and any("Rules-only" in n for n in r["notes"])
        d = r["drafts"][0]
        dec = client.post("/api/agents/follow-up-agent/decide", json={
            "merchant_id": d["merchant_id"], "feature": d["feature"], "channel": "email",
            "subject": d["subject"], "message": d["message"], "decision": "approve"}).json()
        assert dec["status"] == "queued"
        box = client.get("/api/agents/follow-up-agent/outbox").json()
        assert box[0]["merchant_id"] == d["merchant_id"] and box[0]["status"] == "queued"
        stats = client.get("/api/console/stats").json()
        assert any(a["agent"] == "follow-up-agent" for a in stats["agents"])


# --- fix_greeting: the LLM never sees owner names, so any name it writes is replaced ---

import pytest

from app.agents.merchant_data import fix_greeting


@pytest.mark.parametrize("raw, expected", [
    ("Hi Kesar, it's Rushil from AdminZero.", "Hi {first_name}, it's Rushil from AdminZero."),
    ("Hello there!\n\nHope all is well.", "Hi {first_name},\n\nHope all is well."),
    ("Hi {first_name}, all good.", "Hi {first_name}, all good."),
    ("Namaste Saumya ji, kaise ho?", "Hi {first_name}, kaise ho?"),
    ("Hey Saumya - how are you?", "Hi {first_name}, how are you?"),
    ("Quick check-in from Rushil.", "Hi {first_name}, Quick check-in from Rushil."),
    ("Hi Saumya how have orders been this week since the new menu went live", 
     "Hi {first_name}, Hi Saumya how have orders been this week since the new menu went live"),
])
def test_fix_greeting(raw, expected):
    assert fix_greeting(raw) == expected


def test_follow_up_flags_a_message_that_hides_who_is_writing():
    from app.agents.follow_up.rules import check_draft
    from app.agents.merchant_data import MerchantData
    m = MerchantData().get("M0001")
    checks = {c["name"]: c["status"] for c in check_draft(
        "Hi {first_name}, the loyalty program is in your plan. Shall we set it up on a call?\n\nRushil",
        None, "whatsapp", "loyalty_program", m)}
    assert checks["Says it is from AdminZero"] == "warn"
