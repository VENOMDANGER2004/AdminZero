"""Workflow Miner: text mining, log parsing, matching rules, LLM naming with fakes, API."""

import pytest
from fastapi.testclient import TestClient

from app.agents.merchant_data import MerchantData
from app.agents.workflow_miner import LogError, WorkflowMiner
from app.agents.workflow_miner.rules import categorize, parse_log, weeks_covered
from app.agents.workflow_miner.text_mining import cluster_patterns, dot, silhouette, tfidf, tokenize
from app.llm import LLMError, LLMResponse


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
        return LLMResponse(self.data, 900, 300)


@pytest.fixture(scope="module")
def names():
    return [m.business_name for m in MerchantData().all()]


def test_tokenize_removes_names_and_stems():
    assert tokenize("Called Royal Cafe about orders", ["royal cafe"]) == ["call", "order"]


def test_tfidf_vectors_are_unit_length():
    vecs, _ = tfidf([["a1", "b1"], ["a1", "c1"], ["b1", "c1"]], min_df=1, max_df_ratio=1.0)
    assert all(abs(dot(v, v) - 1) < 1e-9 for v in vecs)


def test_clustering_separates_clear_groups():
    docs = [["refund", "customer"]] * 5 + [["campaign", "copy"]] * 5 + [["refund", "timeline", "customer"]] * 3
    vecs, _ = tfidf(docs, min_df=1, max_df_ratio=1.0)
    labels = cluster_patterns(vecs, 0.2)
    assert len(set(labels[:5])) == 1 and labels[0] == labels[10] and labels[0] != labels[5]
    assert silhouette(vecs, labels) > 0.5


def test_parse_log_reads_columns_and_flags_problems():
    rows = "\n".join(f"2026-11-{16 + i % 5},Asha,Task {i},{'x' if i == 0 else 20}" for i in range(12))
    tasks, notes = parse_log("date,person,task,minutes\n" + rows)
    assert len(tasks) == 12 and tasks[1].minutes == 20 and tasks[0].minutes == 15
    assert any("no valid minutes" in n for n in notes)
    assert weeks_covered(tasks) == 1.0
    tasks, notes = parse_log("description\n" + "\n".join(f"Did thing {i}" for i in range(10)))
    assert len(tasks) == 10 and any("No 'minutes' column" in n for n in notes)


@pytest.mark.parametrize("text", ["notes\nhello", "task\n" + "\n".join(["a"] * 5)])
def test_parse_log_rejects_bad_logs(text):
    with pytest.raises(LogError):
        parse_log(text)


@pytest.mark.parametrize("text, cat", [
    ("Checked Peak Cafe's SMS campaign copy before sending", "campaign-qc"),
    ("Made the weekly merchant report in Excel", "report-agent"),
    ("Follow up with Lotus Gym on loyalty setup", "follow-up-agent"),
    ("Called Royal Cafe, orders dropped a lot this month", "win-back-agent"),
    ("Typed Moti Dhaba's menu into the CRM", "onboarding-agent"),
    ("Replied to Peak Cafe asking why payout is on hold", "support-copilot"),
    ("Fixed Coastal Cafe's address in CRM", "self_serve"),
    ("QBR meeting with Urban Kirana owner", "keep_human"),
    ("Watered the office plants", None),
])
def test_categorize(text, cat):
    assert categorize(text) == cat


def test_sample_log_rules_only(names):
    r = WorkflowMiner(Off(), names).run(allow_llm=True)
    s = r["summary"]
    assert s["tasks"] == 353 and s["weeks"] == 4.0 and s["patterns"] >= 10 and s["silhouette"] > 0.3
    opps = {o["category"]: o for o in r["opportunities"]}
    assert {"campaign-qc", "report-agent", "support-copilot", "onboarding-agent"} <= set(opps)
    assert opps["keep_human"]["score"] == 0 and r["opportunities"][0]["is_agent"]
    assert abs(sum(o["share"] for o in r["opportunities"]) - 1) < 0.01
    assert not any(n in p["name"] for p in r["patterns"] for n in names)  # names become <merchant>


def test_llm_names_patterns_but_not_numbers(names):
    first = WorkflowMiner(Off(), names).run()["patterns"][0]["id"]
    fake = FakeLLM({"patterns": [{"id": first, "name": "Building weekly reports", "description": "Making the report."},
                                 {"id": 999, "name": "Ghost"}, {"id": "x"}]})
    r = WorkflowMiner(fake, names).run()
    top = next(p for p in r["patterns"] if p["id"] == first)
    assert top["name"] == "Building weekly reports" and top["typical"]
    assert r["llm_used"] and any("named 1 of" in n for n in r["notes"])


def test_llm_error_keeps_rule_names(names):
    r = WorkflowMiner(FakeLLM(error=LLMError("LLM call failed: APITimeoutError")), names).run()
    assert r["llm_failed"] and r["patterns"][0]["name"]


def test_pasted_log(names):
    log = "task,minutes\n" + "\n".join(
        ["Answered question about payout date,10"] * 6 + ["Checked SMS campaign copy,20"] * 6 + ["Team standup,15"] * 3)
    r = WorkflowMiner(Off(), names).run(log)
    assert r["summary"]["tasks"] == 15 and r["opportunities"][0]["category"] == "campaign-qc"


def test_api(tmp_path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(llm_api_key="", database_path=str(tmp_path / "t.db"),
                              report_db_path=str(tmp_path / "r.db")))
    with TestClient(app) as client:
        assert client.get("/api/agents/workflow-miner/sample").json()["rows"] == 353
        r = client.post("/api/agents/workflow-miner/mine", json={}).json()
        assert r["source"] == "sample log" and r["opportunities"]
        bad = client.post("/api/agents/workflow-miner/mine", json={"csv_text": "foo\nbar"})
        assert bad.status_code == 422 and "task" in bad.json()["detail"]
        runs = client.get("/api/console/runs").json()
        assert any(x["outcome"] == "bad_input" for x in runs)
