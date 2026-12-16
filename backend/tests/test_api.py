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
