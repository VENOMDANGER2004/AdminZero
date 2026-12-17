import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(llm_api_key="", database_path=str(tmp_path / "test.db"))
    with TestClient(create_app(settings)) as c:
        yield c


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["llm_enabled"] is False


def test_agents_registry(client):
    agents = client.get("/api/agents").json()
    assert any(a["id"] == "campaign-qc" and a["status"] == "live" for a in agents)


def test_run_example_and_console(client):
    examples = client.get("/api/agents/campaign-qc/examples").json()
    assert len(examples) == 3

    for ex in examples:
        resp = client.post("/api/agents/campaign-qc/run", json=ex["campaign"])
        assert resp.status_code == 200
        report = resp.json()
        assert report["verdict"] in {"approved", "needs_review", "blocked"}
        assert report["llm_used"] is False
        assert any("Rules-only mode" in n for n in report["notes"])

    stats = client.get("/api/console/stats").json()
    assert stats["totals"]["runs"] == 3
    assert stats["campaign_qc_verdicts"].get("blocked") == 2

    runs = client.get("/api/console/runs?limit=10").json()
    assert len(runs) == 3 and runs[0]["agent"] == "campaign-qc"


def test_invalid_input_rejected(client):
    resp = client.post("/api/agents/campaign-qc/run", json={"merchant_name": "", "channel": "fax", "message": ""})
    assert resp.status_code == 422


def test_client_ip_trusts_forwarding_headers_only_on_vercel(monkeypatch):
    from types import SimpleNamespace

    from app.monitoring import client_ip

    req = SimpleNamespace(headers={"x-forwarded-for": "203.0.113.9, 10.0.0.1"}, client=SimpleNamespace(host="10.0.0.1"))
    monkeypatch.delenv("VERCEL", raising=False)
    assert client_ip(req) == "10.0.0.1"  # a visitor could forge the header, so it is ignored
    monkeypatch.setenv("VERCEL", "1")
    assert client_ip(req) == "203.0.113.9"


def test_every_llm_route_falls_back_to_rules_when_the_demo_limit_is_used_up(tmp_path):
    """With a key set but no LLM runs left for this visitor, each route must answer with rules, not fail.

    The rate-limit branch only runs when an LLM key is set, so the rules-only tests above never reach it.
    """
    settings = Settings(llm_api_key="test-key", database_path=str(tmp_path / "t.db"), demo_rate_limit=0)
    with TestClient(create_app(settings)) as c:
        campaign = c.get("/api/agents/campaign-qc/examples").json()[1]["campaign"]
        banner = c.get("/api/agents/campaign-qc/banner-samples").json()[0]
        calls = [
            ("/api/agents/campaign-qc/run", campaign),
            ("/api/agents/campaign-qc/banner", {"sample_id": banner["id"], **banner["settings"]}),
            ("/api/agents/report-agent/ask", {"question": "Which city has the most merchants?"}),
            ("/api/agents/follow-up-agent/run", {"feature": "loyalty_program", "limit": 2}),
            ("/api/agents/win-back-agent/plan", {"merchant_id": "M0001"}),
            ("/api/agents/support-copilot/ask", {"question": "When do UPI payouts arrive?"}),
            ("/api/agents/workflow-miner/mine", {}),
            ("/api/agents/onboarding-agent/extract", {"sample_id": "clean_form"}),
        ]
        for path, body in calls:
            resp = c.post(path, json=body)
            assert resp.status_code == 200, (path, resp.text[:300])
            assert resp.json().get("llm_used") in (False, None), path
