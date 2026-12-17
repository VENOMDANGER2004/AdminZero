"""Onboarding Document Agent and the Campaign QC banner check: rules, fake vision LLM, API."""

import base64

import pytest
from fastapi.testclient import TestClient

from app.agents.merchant_data import MerchantData
from app.agents.onboarding import OnboardingAgent, sample_image_url, sample_text
from app.agents.onboarding.rules import clean_phone, gstin_check_char, read_text, validate, verdict
from app.images import valid_image
from app.llm import LLMError, LLMResponse

PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 40).decode()


class Off:
    enabled = False
    model = None


class FakeVision:
    enabled = True
    model = "fake"

    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    def chat_json(self, system, user, temperature=0.2, images=None):
        self.calls.append({"user": user, "images": images})
        if self.error:
            raise self.error
        return LLMResponse(self.data, 1200, 200)


@pytest.fixture(scope="module")
def merchants():
    return [m.public() for m in MerchantData().all()]


def status(checks, cid):
    return next(c["status"] for c in checks if c["id"] == cid)


def test_gstin_checksum_matches_known_numbers():
    assert gstin_check_char("27AAPFU0939F1Z") == "V"
    assert gstin_check_char("29AAGCB7383J1Z") == "4"


def test_clean_phone():
    assert clean_phone("+91 98201 45678") == "9820145678"
    assert clean_phone("09820145678") == "9820145678"


def test_read_text_finds_fields_and_items():
    r = read_text(sample_text("form_with_mistakes"))
    assert r["fields"]["city"] == "Mumbai" and r["fields"]["gstin"] == "24AAGCC5521M1ZK"
    assert r["fields"]["fssai"] is None
    assert {"name": "Bun Maska", "price": None} in r["items"] and len(r["items"]) == 5


def test_clean_sample_is_ready(merchants):
    r = read_text(sample_text("clean_form"))
    checks = validate(r["fields"], r["items"], merchants)
    assert verdict(checks) == "ready", [c for c in checks if c["status"] != "pass"]


def test_mistakes_are_all_caught(merchants):
    r = read_text(sample_text("form_with_mistakes"))
    checks = validate(r["fields"], r["items"], merchants)
    for cid in ("phone", "email", "pin", "gstin", "fssai", "items"):
        assert status(checks, cid) == "fail", cid
    gst = next(c for c in checks if c["id"] == "gstin")["detail"]
    assert "checksum" in gst and "Gujarat" in gst


def test_duplicate_merchant_is_caught(merchants):
    r = read_text(sample_text("duplicate_merchant"))
    checks = validate(r["fields"], r["items"], merchants)
    assert status(checks, "duplicate") == "fail" and verdict(checks) == "needs_fixes"
    same_name_other_city = validate({**r["fields"], "city": "Jaipur", "pin_code": "302001",
                                     "gstin": None}, r["items"], merchants)
    assert status(same_name_other_city, "duplicate") == "warn"


def test_non_food_business_needs_no_fssai(merchants):
    fields = {"business_name": "Volt Gadgets", "owner_name": "A B", "category": "Electronics",
              "phone": "9820012345", "city": "Delhi", "pin_code": "110001"}
    assert not any(c["id"] == "fssai" for c in validate(fields, [], merchants))


def test_vision_llm_reads_image_and_rules_still_check(merchants):
    fake = FakeVision({"business_name": "Chai Tapri Express", "owner_name": "Arjun Kale", "category": "Cafe",
                       "phone": "98765 4321", "city": "Mumbai", "pin_code": "380015", "gstin": None,
                       "items": [{"name": "Vada Pav", "price": "₹25"}, {"name": "", "price": 5}]})
    r = OnboardingAgent(fake, merchants).run(image=PNG)
    assert r["read_by"] == "vision LLM" and fake.calls[0]["images"] == [PNG]
    assert r["items"] == [{"name": "Vada Pav", "price": 25.0}]
    assert status(r["checks"], "phone") == "fail" and r["verdict"] == "needs_fixes"


def test_llm_error_falls_back_to_text(merchants):
    r = OnboardingAgent(FakeVision(error=LLMError("LLM call failed: APITimeoutError")), merchants).run(
        image=PNG, text=sample_text("clean_form"))
    assert r["llm_failed"] and r["read_by"].startswith("rules") and r["verdict"] == "ready"


def test_rules_only_ignores_image(merchants):
    r = OnboardingAgent(Off(), merchants).run(image=PNG, text=sample_text("clean_form"))
    assert r["read_by"].startswith("rules") and not r["llm_used"]


def test_valid_image():
    assert valid_image(PNG) and valid_image(sample_image_url("clean_form"))
    assert not valid_image("data:image/png;base64,bm90IGFuIGltYWdl")  # "not an image"
    assert not valid_image("data:text/html;base64,PGgxPg==")
    assert not valid_image("data:image/png;base64,***")


@pytest.fixture()
def client(tmp_path):
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(llm_api_key="", database_path=str(tmp_path / "t.db"),
                              report_db_path=str(tmp_path / "r.db")))
    with TestClient(app) as c:
        yield c


def test_onboarding_api(client):
    s = client.get("/api/agents/onboarding-agent/samples").json()
    assert len(s["samples"]) == 3
    assert client.get(s["samples"][0]["image"]).headers["content-type"] == "image/png"
    r = client.post("/api/agents/onboarding-agent/extract", json={"sample_id": "clean_form"}).json()
    assert r["verdict"] == "ready" and r["read_by"].startswith("rules")
    assert client.post("/api/agents/onboarding-agent/extract", json={"image": PNG}).status_code == 422
    ok = client.post("/api/agents/onboarding-agent/submit", json={"fields": r["fields"], "items": r["items"]}).json()
    assert ok["status"] == "queued" and ok["draft_id"].startswith("NEW-")
    bad = client.post("/api/agents/onboarding-agent/submit",
                      json={"fields": {**r["fields"], "phone": "123"}, "items": r["items"]}).json()
    assert bad["status"] == "blocked"
    assert len(client.get("/api/agents/onboarding-agent/queue").json()) == 1


def test_banner_api_rules_only(client):
    samples = client.get("/api/agents/campaign-qc/banner-samples").json()
    by_id = {s["id"]: s for s in samples}
    good = client.post("/api/agents/campaign-qc/banner",
                       json={"sample_id": "good_banner", **by_id["good_banner"]["settings"]}).json()
    assert good["read_by"] == "typed text" and good["counts"]["fail"] == 0
    assert not any(c["id"] in ("length", "opt_out") for c in good["checks"])
    bad = client.post("/api/agents/campaign-qc/banner",
                      json={"sample_id": "bad_banner", **by_id["bad_banner"]["settings"]}).json()
    failed = {c["id"] for c in bad["checks"] if c["status"] == "fail"}
    assert bad["verdict"] == "blocked" and {"discount_match", "promo_code"} <= failed
    assert client.post("/api/agents/campaign-qc/banner", json={"merchant_name": "X", "image": PNG}).status_code == 422
