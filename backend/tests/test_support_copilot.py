"""Support Copilot: retrieval, escalation rules, grounding checks, LLM with fakes, API."""

import pytest
from fastapi.testclient import TestClient

from app.agents.support_copilot import SupportCopilot
from app.agents.support_copilot.retrieval import BM25, load_passages, tokenize
from app.agents.support_copilot.rules import is_upset, match_escalation, ungrounded_numbers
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
        return LLMResponse(self.data, 500, 80)


@pytest.fixture(scope="module")
def index():
    return BM25(load_passages())


def test_policies_load_as_sections():
    ps = load_passages()
    assert len(ps) >= 25 and all("#" in p.id and p.text for p in ps)
    assert len({p.id for p in ps}) == len(ps)


def test_tokenize_maps_synonyms():
    assert "payout" in tokenize("When is my settlement?")
    assert "chargeback" in tokenize("customer raised a dispute")
    assert "the" not in tokenize("the payout")


@pytest.mark.parametrize("question, section", [
    ("When will I get my money from yesterday's UPI payments?", "payouts#when-payouts-arrive"),
    ("A customer disputed a payment, what should I do?", "refunds-and-chargebacks#chargebacks"),
    ("Do loyalty points expire?", "loyalty#points-expiry"),
    ("Can I offer cash on delivery?", "online-store#cash-on-delivery"),
    ("Is there a minimum payout?", "payouts#minimum-payout-and-fees"),
    ("What documents do I need?", "kyc-and-account#documents-needed"),
    ("Why is my payout on hold?", "payouts#payouts-on-hold"),
])
def test_retrieval_finds_the_right_section(index, question, section):
    assert index.search(question)[0][0].id == section


@pytest.mark.parametrize("question, team", [
    ("I will send a legal notice", "Legal"),
    ("Someone logged into my account", "Risk & Security"),
    ("Someone changed my bank account and password, I did not do it", "Risk & Security"),
    ("A refund went out that we never approved", "Risk & Security"),
    ("My settlement account was changed without my permission", "Risk & Security"),
    ("I think my account is compromised", "Risk & Security"),
    ("I did not make this payment", "Risk & Security"),
    ("Please delete my data", "Privacy"),
    ("My payout of Rs 4,000 has not been credited", "Payments Ops"),
    ("Can you waive the fee this month?", "Account Manager"),
])
def test_escalation_rules(question, team):
    assert match_escalation(question).team == team


@pytest.mark.parametrize("question", [
    "What is the fee on the Growth plan? Is it ₹999?",
    "How do I change my bank account for payouts?",
    "How do I reset my password?",
    "My store stopped loading, I didn't change anything",
])
def test_no_escalation_for_plain_questions(question):
    assert match_escalation(question) is None


def test_upset_detection():
    assert is_upset("This is the WORST service EVER, TOTALLY useless")
    assert not is_upset("When do payouts arrive?")


def test_ungrounded_numbers():
    ps = load_passages()
    payouts = [p for p in ps if p.id == "payouts#when-payouts-arrive"]
    assert ungrounded_numbers("Net banking payments settle in two business days, after 11 pm", payouts) == []
    assert ungrounded_numbers("Payouts arrive within 3 hours", payouts) == ["3"]


def test_rules_only_answers_and_escalates():
    c = SupportCopilot(Off())
    r = c.run("Can I send SMS offers at 11 pm?")
    assert r["decision"] == "answered" and "9 pm" in r["answer"] and r["written_by"] == "policy"
    r = c.run("Someone logged into my account and changed my bank details")
    assert r["decision"] == "escalated" and c.handoff(r)["team"] == "Risk & Security"
    r = c.run("Can you get me a business loan?")
    assert r["decision"] == "escalated" and c.handoff(r)["reason"].startswith("No policy")
    r = c.run("My payout of ₹12,400 from 10 Dec has not reached my bank")
    assert r["decision"] == "answered_and_escalated" and c.handoff(r)["team"] == "Payments Ops"


def test_llm_answer_with_valid_citation_is_kept():
    fake = FakeLLM({"answerable": True, "answer": "Promotional SMS can only go out between 9 am and 9 pm, "
                    "so 11 pm is not allowed.", "citations": ["campaigns#sms-rules"]})
    r = SupportCopilot(fake).run("Can I send SMS offers at 11 pm?")
    assert r["written_by"] == "llm" and r["citations"] == ["campaigns#sms-rules"] and r["decision"] == "answered"
    assert "[campaigns#sms-rules]" in fake.calls[0]


def test_llm_answer_with_made_up_number_is_replaced():
    fake = FakeLLM({"answerable": True, "answer": "SMS can be sent until 11 pm with a ₹50 fee.",
                    "citations": ["campaigns#sms-rules"]})
    r = SupportCopilot(fake).run("Can I send SMS offers at 11 pm?")
    assert r["written_by"] == "policy" and any("numbers not in the cited policy" in n for n in r["notes"])


def test_llm_citing_unknown_section_is_replaced():
    fake = FakeLLM({"answerable": True, "answer": "Yes, between 9 am and 9 pm.", "citations": ["made-up#x"]})
    r = SupportCopilot(fake).run("Can I send SMS offers at 11 pm?")
    assert r["written_by"] == "policy" and any("cited no policy" in n for n in r["notes"])


def test_llm_not_answerable_escalates():
    r = SupportCopilot(FakeLLM({"answerable": False, "answer": "", "citations": []})).run(
        "Do loyalty points expire?")
    assert r["decision"] == "escalated"


def test_llm_error_falls_back_to_policy_quote():
    r = SupportCopilot(FakeLLM(error=LLMError("LLM call failed: RateLimitError"))).run("Do loyalty points expire?")
    assert r["llm_failed"] and r["decision"] == "answered" and r["written_by"] == "policy"


def test_escalate_only_questions_never_call_the_llm():
    fake = FakeLLM({"answerable": True, "answer": "x", "citations": []})
    SupportCopilot(fake).run("I will take you to court")
    assert fake.calls == []


def test_api(tmp_path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(llm_api_key="", database_path=str(tmp_path / "t.db"),
                              report_db_path=str(tmp_path / "r.db")))
    with TestClient(app) as client:
        pol = client.get("/api/agents/support-copilot/policies").json()
        assert len(pol["documents"]) == 7 and len(pol["examples"]) >= 5
        r = client.post("/api/agents/support-copilot/ask", json={"question": "Do loyalty points expire?"}).json()
        assert r["decision"] == "answered" and r["citations"][0]["cited"] and r["handoff"] is None
        r = client.post("/api/agents/support-copilot/ask", json={"question": "Please delete my data"}).json()
        assert r["decision"] == "escalated" and r["handoff"]["team"] == "Privacy"
