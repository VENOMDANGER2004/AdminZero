"""The LLM step, tested with fake clients (no network, no key needed)."""

from datetime import date

from app.agents.campaign_qc import CampaignInput, CampaignQCAgent
from app.agents.campaign_qc.examples import example_campaigns
from app.llm import LLMError, LLMResponse, parse_json_object

TODAY = date(2026, 12, 17)


class FakeLLM:
    enabled = True
    model = "fake"

    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, []

    def chat_json(self, system, user, temperature=0.2):
        self.calls.append(user)
        if self.error:
            raise self.error
        return LLMResponse(data=self.data, tokens_in=120, tokens_out=60)


def _broken_campaign():
    return CampaignInput(**example_campaigns(TODAY)[1]["campaign"])


def test_llm_review_runs_and_is_grounded_in_offer_settings():
    fake = FakeLLM({"summary": "Several factual errors.", "issues": ["Tone is pushy"],
                    "suggested_subject": None, "suggested_copy": "PeakFit: 25% off whey, now Rs. 1500. Code FIT25."})
    result = CampaignQCAgent(fake).run(_broken_campaign(), today=TODAY)
    assert result["llm_used"] is True
    assert result["llm_review"].suggested_copy.startswith("PeakFit")
    assert result["tokens_in"] == 120
    prompt = fake.calls[0]
    assert '"promo_code": "FIT25"' in prompt and "RULE CHECKS THAT FAILED" in prompt


def test_llm_failure_falls_back_to_rules():
    fake = FakeLLM(error=LLMError("LLM call failed: APITimeoutError"))
    result = CampaignQCAgent(fake).run(_broken_campaign(), today=TODAY)
    assert result["llm_used"] is False and result["llm_failed"] is True
    assert result["verdict"] == "blocked"
    assert any("skipped" in n for n in result["notes"])


def test_llm_skipped_when_not_allowed():
    fake = FakeLLM({"summary": "x"})
    CampaignQCAgent(fake).run(_broken_campaign(), today=TODAY, allow_llm=False)
    assert fake.calls == []


def test_parse_json_object_handles_fences_and_prose():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Here you go: {"a": 2} hope it helps') == {"a": 2}


def test_prompt_leaves_out_prices_when_the_offer_math_is_wrong():
    from app.agents.campaign_qc.prompts import build_user_prompt
    from app.agents.campaign_qc.rules import run_all_checks

    broken = _broken_campaign()  # Rs. 2,000 with 25% off is set as Rs. 1,600
    prompt = build_user_prompt(broken, run_all_checks(broken, TODAY))
    assert '"final_price": null' in prompt and '"original_price": null' in prompt
    assert "Do not state any price" in prompt

    clean = CampaignInput(**example_campaigns(TODAY)[0]["campaign"])
    prompt = build_user_prompt(clean, run_all_checks(clean, TODAY))
    assert '"final_price": null' not in prompt and "Do not state any price" not in prompt
