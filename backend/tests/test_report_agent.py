"""Report Agent: SQL guard, saved reports, question matching, the LLM path (with fake clients) and the API."""

import pytest
from fastapi.testclient import TestClient

from app.agents.report_agent import ReportAgent, ReportStore
from app.agents.report_agent.data import QueryError
from app.agents.report_agent.reports import SAVED_REPORTS, Params, extract_params, inr, match_report
from app.agents.report_agent.weekly import build_weekly_report
from app.config import Settings
from app.llm import LLMError, LLMResponse
from app.main import create_app


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return ReportStore(tmp_path_factory.mktemp("report") / "report.db")


class FakeLLM:
    """Returns queued responses in order; an Exception in the queue is raised instead."""

    enabled = True
    model = "fake"

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def chat_json(self, system, user, temperature=0.2):
        self.calls.append((system, user))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResponse(data=item, tokens_in=100, tokens_out=40)


class NoLLM:
    enabled = False
    model = None


# --------------------------------------------------------------------------- data and guard


def test_data_loads_without_contact_details(store):
    assert store.info.merchants == 60
    assert store.info.end.isoformat() == "2026-12-15"
    assert "owner_email" not in store.schema_text()
    with pytest.raises(QueryError, match="no such column"):
        store.query("SELECT owner_email FROM merchants")


@pytest.mark.parametrize("sql, message", [
    ("DELETE FROM merchants", "Only SELECT"),
    ("WITH x AS (SELECT 1) DELETE FROM merchants", "not allowed"),
    ("SELECT 1; DROP TABLE merchants", "one SQL statement"),
    ("SELECT name FROM sqlite_master", "not allowed"),
    ("SELECT * FROM pragma_table_info('merchants')", "not allowed"),
    ("SELECT randomblob(100000000)", "not allowed"),
    ("SELECT load_extension('evil')", "not allowed"),
    ("SELECT date('now')", "data ends on 2026-12-15"),
    ("SELECT CURRENT_DATE", "data ends on 2026-12-15"),
    ("", "empty"),
])
def test_guard_refuses(store, sql, message):
    with pytest.raises(QueryError, match=message):
        store.query(sql)


def test_guard_allows_reads_ctes_and_date_functions(store):
    result = store.query("""
        WITH g AS (SELECT merchant_id, SUM(gmv) AS gmv FROM daily_metrics
                   WHERE date BETWEEN date('2026-12-15', '-6 days') AND '2026-12-15' GROUP BY merchant_id)
        SELECT m.city, ROUND(SUM(g.gmv)) AS gmv, COUNT(*) AS n FROM g JOIN merchants m USING (merchant_id)
        GROUP BY m.city ORDER BY gmv DESC -- top cities
    """)
    assert result.columns == ["city", "gmv", "n"]
    assert len(result.rows) == 10


def test_guard_stops_slow_queries_and_caps_rows(store):
    with pytest.raises(QueryError, match="longer than"):
        store.query("WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT max(n) FROM r",
                    timeout_s=0.3)
    result = store.query("SELECT * FROM daily_metrics", max_rows=50)
    assert len(result.rows) == 50 and result.truncated


# --------------------------------------------------------------------------- saved reports


@pytest.mark.parametrize("report", SAVED_REPORTS, ids=lambda r: r.id)
def test_every_saved_report_runs_and_has_a_headline(store, report):
    params = Params(days=report.default_days, limit=10)
    result = store.query(report.sql, params.bind(store.info))
    assert result.rows, report.id
    headline = report.headline(result, params, store.info)
    assert headline and "None" not in headline


@pytest.mark.parametrize("question, report_id", [
    ("How did we do last week?", "business_summary"),
    ("Sales in Bangalore last month", "business_summary"),
    ("show me the top 5 merchants in Mumbai", "top_merchants"),
    ("GMV by category last 30 days", "gmv_by_category"),
    ("revenue by city", "gmv_by_city"),
    ("which restaurants are declining", "declining_merchants"),
    ("merchants at risk of churn", "declining_merchants"),
    ("who had zero orders in the last 14 days", "inactive_merchants"),
    ("loyalty program adoption by plan", "feature_adoption"),
    ("daily orders trend over the past 2 months", "daily_trend"),
    ("GMV per account manager", "account_managers"),
    ("do whatsapp campaigns work?", "campaign_days"),
    ("repeat customers by category", "repeat_customers"),
])
def test_questions_match_the_right_report(question, report_id):
    report, _ = match_report(question)
    assert report is not None and report.id == report_id


def test_unrelated_question_matches_nothing():
    assert match_report("what is the weather in Pune")[0] is None


def test_parameters_are_read_from_the_question(store):
    report, _ = match_report("top 3 bakeries in Bangalore over the last 2 weeks")
    params, notes = extract_params("top 3 bakeries in Bangalore over the last 2 weeks", report, store.info)
    assert (params.days, params.limit, params.city, params.category) == (14, 3, "Bengaluru", "Bakery")
    assert notes == []


def test_period_is_shortened_to_fit_the_data(store):
    report, _ = match_report("business summary for the last 120 days")
    params, notes = extract_params("business summary for the last 120 days", report, store.info)
    assert params.days == 45 and "shortened" in notes[0]


def test_indian_rupee_format():
    assert inr(1234567) == "₹12,34,567"
    assert inr(999) == "₹999"
    assert inr(-120000.4) == "-₹1,20,000"


def test_weekly_report(store):
    report = build_weekly_report(store)
    assert report["subject"].endswith("09 Dec 2026 to 15 Dec 2026")
    assert [s["id"] for s in report["sections"]] == [
        "business_summary", "top_merchants", "declining_merchants", "inactive_merchants"]
    assert "<table" in report["html"] and "₹" in report["text"]


# --------------------------------------------------------------------------- agent paths


def test_rules_only_mode_uses_saved_reports(store):
    result = ReportAgent(NoLLM(), store).run("top 5 merchants in Mumbai this week")
    assert result["source"] == "saved_report" and result["report_id"] == "top_merchants"
    assert result["closest_match"] is True and any("Closest saved report" in n for n in result["notes"])
    assert len(result["rows"]) == 5 and all(r[2] == "Mumbai" for r in result["rows"])
    assert result["llm_used"] is False


def test_llm_writes_sql_and_summarises(store):
    fake = FakeLLM(
        {"title": "Pro merchants by city", "sql": "SELECT city, COUNT(*) AS merchants FROM merchants "
                                                  "WHERE plan = 'Pro' GROUP BY city ORDER BY merchants DESC"},
        {"summary": "Pro merchants are spread across the cities shown."},
    )
    result = ReportAgent(fake, store).run("How many Pro merchants are there in each city?")
    assert result["source"] == "llm_sql" and result["title"] == "Pro merchants by city"
    assert result["columns"] == ["city", "merchants"] and result["rows"]
    assert result["summary"].startswith("Pro merchants")
    assert result["chart"] == {"label": "city", "value": "merchants"}
    assert result["tokens_in"] == 200 and not result["llm_failed"]
    system, user = fake.calls[0]
    assert "2026-12-15" in system and "owner_email" not in system and "QUESTION:" in user
    summary_prompt = fake.calls[1][1]
    assert '"merchants"' in summary_prompt and "ROWS:" in summary_prompt


def test_refused_query_is_sent_back_once_with_the_error(store):
    fake = FakeLLM(
        {"title": "x", "sql": "SELECT COUNT(*) AS n FROM merchants WHERE onboarded_on > date('now', '-30 days')"},
        {"title": "Recent merchants", "sql": "SELECT COUNT(*) AS n FROM merchants WHERE onboarded_on > '2026-11-15'"},
        {"summary": "Some merchants joined in the last 30 days."},
    )
    result = ReportAgent(fake, store).run("How many merchants joined in the last 30 days?")
    assert result["source"] == "llm_sql" and result["sql_attempts"] == 2
    retry_prompt = fake.calls[1][1]
    assert "previous query failed" in retry_prompt and "2026-12-15" in retry_prompt
    assert any("asked to fix it" in n for n in result["notes"])


def test_destructive_sql_twice_falls_back_to_saved_report(store):
    fake = FakeLLM({"title": "x", "sql": "DROP TABLE merchants"}, {"title": "x", "sql": "DELETE FROM merchants"})
    result = ReportAgent(fake, store).run("Which merchants are declining?")
    assert result["source"] == "saved_report" and result["report_id"] == "declining_merchants"
    assert result["llm_failed"] is True and result["closest_match"] is True
    assert store.query("SELECT COUNT(*) FROM merchants").rows == [[60]]


def test_llm_error_falls_back_to_saved_report(store):
    result = ReportAgent(FakeLLM(LLMError("LLM call failed: RateLimitError")), store).run("How did we do last week?")
    assert result["source"] == "saved_report" and result["llm_failed"] is True
    assert any("RateLimitError" in n for n in result["notes"])
    assert not any("was used instead" in n for n in result["notes"])


def test_llm_error_with_no_matching_report_says_so(store):
    result = ReportAgent(FakeLLM(LLMError("LLM call failed: APITimeoutError")), store).run("Tell me a joke")
    assert result["source"] == "no_match"
    assert result["notes"] == ["The LLM could not write a query (LLM call failed: APITimeoutError)."]


def test_llm_declines_unanswerable_question(store):
    fake = FakeLLM({"title": "", "sql": None, "explanation": "There is no weather data."})
    result = ReportAgent(fake, store).run("What will the weather be in Pune?")
    assert result["source"] == "no_match" and result["suggestions"]
    assert any("no weather data" in n for n in result["notes"])


def test_summary_failure_still_returns_rows(store):
    fake = FakeLLM({"title": "Plans", "sql": "SELECT plan, COUNT(*) AS n FROM merchants GROUP BY plan"},
                   LLMError("LLM call failed: Timeout"))
    result = ReportAgent(fake, store).run("Merchants per plan?")
    assert result["source"] == "llm_sql" and len(result["rows"]) == 3
    assert result["summary"] == "The query returned 3 rows." and result["llm_failed"] is True


# --------------------------------------------------------------------------- API


@pytest.fixture()
def client(tmp_path):
    settings = Settings(llm_api_key="", database_path=str(tmp_path / "runs.db"),
                        report_db_path=str(tmp_path / "report.db"))
    with TestClient(create_app(settings)) as c:
        yield c


def test_api_catalog_ask_weekly_and_console(client):
    catalog = client.get("/api/agents/report-agent/catalog").json()
    assert catalog["data_through"] == "2026-12-15" and len(catalog["saved_reports"]) == len(SAVED_REPORTS)

    answer = client.post("/api/agents/report-agent/ask", json={"question": "GMV by city this month"}).json()
    assert answer["source"] == "saved_report" and answer["report_id"] == "gmv_by_city"
    assert answer["row_count"] == 10 and answer["chart"]["label"] == "city"
    assert any("Rules-only mode" in n for n in answer["notes"]) and answer["closest_match"] is True

    saved = client.post("/api/agents/report-agent/ask", json={"report_id": "feature_adoption"}).json()
    assert saved["title"] == "Feature adoption by plan" and saved["notes"] == [] and not saved["closest_match"]

    nothing = client.post("/api/agents/report-agent/ask", json={"question": "tell me a joke"}).json()
    assert nothing["source"] == "no_match" and len(nothing["suggestions"]) == len(SAVED_REPORTS)

    weekly = client.get("/api/agents/report-agent/weekly").json()
    assert weekly["subject"].startswith("AdminZero weekly merchant report")
    page = client.get("/api/agents/report-agent/weekly.html")
    assert page.headers["content-type"].startswith("text/html") and "<table" in page.text

    stats = client.get("/api/console/stats").json()
    assert stats["report_agent_outcomes"] == {"saved_report": 2, "no_match": 1, "weekly_report": 2}
    agents = {a["id"]: a for a in client.get("/api/agents").json()}
    assert agents["report-agent"]["status"] == "live"


def test_api_rejects_empty_requests(client):
    assert client.post("/api/agents/report-agent/ask", json={}).status_code == 422
    assert client.post("/api/agents/report-agent/ask", json={"question": "  "}).status_code == 422
