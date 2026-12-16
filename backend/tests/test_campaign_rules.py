from datetime import date, timedelta

from app.agents.campaign_qc.examples import example_campaigns
from app.agents.campaign_qc.rules import run_all_checks, score_checks, sms_segments
from app.agents.campaign_qc.schemas import CampaignInput

TODAY = date(2026, 12, 17)


def _checks(**overrides):
    base = dict(
        merchant_name="Kesar Kitchen",
        channel="whatsapp",
        message="Kesar Kitchen: 20% off all thalis, now Rs. 400. Use code KESAR20. Valid till 27 Dec. "
        "T&C apply. Reply STOP to opt out.",
        discount_type="percent",
        discount_value=20,
        original_price=500,
        final_price=400,
        promo_code="KESAR20",
        start_date=TODAY.isoformat(),
        end_date=(TODAY + timedelta(days=10)).isoformat(),
    )
    base.update(overrides)
    return {c.id: c for c in run_all_checks(CampaignInput(**base), TODAY)}


def test_clean_campaign_passes():
    checks = _checks()
    assert all(c.status == "pass" for c in checks.values()), {k: c.detail for k, c in checks.items() if c.status != "pass"}


def test_discount_mismatch_fails():
    checks = _checks(message="Kesar Kitchen: 30% off, code KESAR20, till 27 Dec. T&C apply. Reply STOP.")
    assert checks["discount_match"].status == "fail"
    assert "30%" in checks["discount_match"].detail


def test_discount_spelled_out_as_percent_counts():
    for words in ("20 percent off", "20 per cent off", "Get 20 percent"):
        checks = _checks(message=f"Kesar Kitchen: {words} all thalis, now Rs. 400. Use code KESAR20. "
                         "Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
        assert checks["discount_match"].status == "pass", (words, checks["discount_match"].detail)
    checks = _checks(message="Kesar Kitchen: 30 percent off, code KESAR20, till 27 Dec. T&C apply. Reply STOP.")
    assert checks["discount_match"].status == "fail" and "30%" in checks["discount_match"].detail


def test_price_math_fails_with_expected_price():
    checks = _checks(final_price=450)
    assert checks["price_math"].status == "fail"
    assert "₹400" in checks["price_math"].detail


def test_flat_discount_math():
    checks = _checks(discount_type="flat", discount_value=100, final_price=400,
                     message="Kesar Kitchen: Rs. 100 off, now Rs. 400. Code KESAR20. Till 27 Dec. T&C apply. Reply STOP.")
    assert checks["discount_match"].status == "pass"
    assert checks["price_math"].status == "pass"


def test_wrong_date_in_copy_fails():
    checks = _checks(message="Kesar Kitchen: 20% off, Rs. 400, code KESAR20. Ends 30 Dec. T&C apply. Reply STOP.")
    assert checks["dates"].status == "fail"
    assert "30 Dec" in checks["dates"].detail


def test_expired_offer_fails():
    checks = _checks(start_date=(TODAY - timedelta(days=9)).isoformat(),
                     end_date=(TODAY - timedelta(days=1)).isoformat())
    assert checks["dates"].status == "fail"
    assert "already ended" in checks["dates"].detail


def test_wrong_promo_code_fails():
    checks = _checks(message="Kesar Kitchen: 20% off, Rs. 400, use code KESAR10. Till 27 Dec. T&C apply. Reply STOP.")
    assert checks["promo_code"].status == "fail"
    assert "KESAR10" in checks["promo_code"].detail


def test_placeholder_fails():
    checks = _checks(message="Hi {name}, Kesar Kitchen 20% off, Rs. 400, code KESAR20, till 27 Dec. T&C apply. Reply STOP.")
    assert checks["placeholders"].status == "fail"


def test_rupee_symbol_forces_unicode_sms():
    encoding, units, segments, non_gsm = sms_segments("Get ₹100 off today")
    assert encoding == "Unicode" and "₹" in non_gsm and segments == 1
    encoding, *_ = sms_segments("Get Rs. 100 off today")
    assert encoding == "GSM-7"


def test_long_unicode_sms_warns():
    msg = "Kesar Kitchen: 20% off, ₹400, code KESAR20, till 27 Dec. T&C apply. Reply STOP to opt out of these offers."
    checks = _checks(channel="sms", message=msg)
    assert checks["length"].status == "warn"
    assert "Unicode" in checks["length"].detail


def test_shortener_in_sms_warns():
    checks = _checks(channel="sms", message="Kesar Kitchen 20% off Rs. 400 code KESAR20 till 27 Dec. "
                     "T&C apply. bit.ly/kk Reply STOP")
    assert checks["links"].status == "warn"
    assert "DLT" in checks["links"].detail


def test_email_needs_unsubscribe_and_subject():
    checks = _checks(channel="email", subject=None)
    assert checks["length"].status == "fail"
    assert checks["opt_out"].status == "fail"


CHAI = dict(merchant_name="Chai Point Cafe", promo_code="CHAI10", discount_value=10,
            original_price=100, final_price=90)


def test_promo_code_does_not_count_as_merchant_name():
    checks = _checks(**CHAI, message="Brew House: 10% off all coffee, Rs. 100 now Rs. 90. Code CHAI10. "
                     "Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
    assert checks["merchant_name"].status == "warn"
    assert "Brew House" in checks["merchant_name"].detail


def test_product_word_alone_is_not_merchant_name():
    checks = _checks(**CHAI, message="Brew House: 10% off all chai, Rs. 100 now Rs. 90. Code CHAI10. "
                     "Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
    assert checks["merchant_name"].status == "warn"


def test_merchant_name_link_is_not_a_mention():
    checks = _checks(message="20% off all thalis, now Rs. 400. Use code KESAR20. Valid till 27 Dec. "
                     "T&C apply. https://kesarkitchen.in Reply STOP to opt out.")
    assert checks["merchant_name"].status == "warn"


def test_short_or_split_merchant_name_passes():
    for msg in ("Chai Point: 10% off, Rs. 100 now Rs. 90.", "CHAI POINT CAFE: 10% off, Rs. 100 now Rs. 90."):
        checks = _checks(**CHAI, message=msg + " Code CHAI10. Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
        assert checks["merchant_name"].status == "pass", msg
    checks = _checks(merchant_name="PeakFit Supplements", message="Peak Fit: 20% off all whey, now Rs. 400. "
                     "Use code KESAR20. Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
    assert checks["merchant_name"].status == "pass"


def test_promo_code_and_stop_are_not_shouting():
    checks = _checks(**CHAI, message="Chai Point Cafe: BEST chai, GREAT deal. 10% off, Rs. 100 now Rs. 90. "
                     "Code CHAI10. Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
    assert checks["claims_tone"].status == "pass", checks["claims_tone"].detail


def test_three_real_caps_words_still_warn():
    checks = _checks(**CHAI, message="Chai Point Cafe: BEST chai, GREAT deal, HUGE savings. 10% off, Rs. 100 "
                     "now Rs. 90. Code CHAI10. Valid till 27 Dec. T&C apply. Reply STOP to opt out.")
    assert checks["claims_tone"].status == "warn"
    assert "CHAI" not in checks["claims_tone"].detail and "STOP" not in checks["claims_tone"].detail


def test_announcement_without_offer_needs_no_end_date_in_copy():
    checks = _checks(discount_type="none", discount_value=None, original_price=None, final_price=None,
                     promo_code=None, message="Kesar Kitchen opens its new outlet on 20 Dec! Reply STOP to opt out.")
    assert checks["dates"].status == "pass", checks["dates"].detail


def test_announcement_with_bad_dates_still_fails():
    checks = _checks(discount_type="none", discount_value=None, original_price=None, final_price=None,
                     promo_code=None, start_date=(TODAY - timedelta(days=9)).isoformat(),
                     end_date=(TODAY - timedelta(days=1)).isoformat(),
                     message="Kesar Kitchen opens its new outlet soon! Reply STOP to opt out.")
    assert checks["dates"].status == "fail"


def test_examples_have_expected_verdicts():
    verdicts = {}
    for ex in example_campaigns(TODAY):
        checks = run_all_checks(CampaignInput(**ex["campaign"]), TODAY)
        verdicts[ex["label"]] = score_checks(checks)[0]
    assert verdicts == {
        "Clean WhatsApp offer": "approved",
        "Broken SMS blast": "blocked",
        "Expired email campaign": "blocked",
    }
