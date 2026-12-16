# Report Agent: Team Playbook

## What it does

The Report Agent answers questions about merchant performance in plain English, such as "Which cafes in Mumbai grew the most this month?" or "Who had no orders this week?". It returns a short summary, a table you can download as CSV, a chart where one fits, and the SQL it ran.

It also builds the **weekly merchant report**: an email with the week at a glance, the top merchants, merchants with falling GMV and merchants with no orders. n8n sends it every Monday.

## The workflow it replaces

**Before:** every week someone exports order data, builds pivot tables, works out week-on-week changes, spots the merchants who dropped off, pastes it all into an email and sends it. Ad-hoc questions from the team wait until someone has time to pull the numbers.

**After:** the weekly email arrives on its own, and anyone can ask a question and get the answer, with the query behind it, in seconds.

## How to use it

1. Open **Report Agent** on the AdminZero site.
2. Type a question and select **Ask**, or select one of the **saved reports**.
3. Read the summary, then check the table. The summary's numbers come from the table.
4. Select **Show the SQL** to see exactly what was counted. Select **Download CSV** to take the data into a spreadsheet.
5. To see this week's email, select **Preview this week's email**.

"Today" in every report is the last day in the data (15 Dec 2026 for the demo data), so "last 7 days" means the 7 days up to and including that day.

## Two ways it answers

| | With an LLM key | Without a key (rules-only mode) |
|---|---|---|
| What you can ask | Anything the two tables can answer | The questions the saved reports cover |
| How | The LLM writes one SQL query; the guard checks it; the LLM summarises the rows | Your question is matched to a saved report by keywords; period, city, category and "top N" are read from the question |
| Summary | Written by the LLM from the rows, told to use only numbers in the rows | Written by a fixed template from the rows |
| Shown as | **LLM-written SQL** | **Saved report** |

If the LLM hits the demo rate limit, the agent uses the saved reports for that question and says so. If the LLM call fails, or it writes a query that is refused twice, the agent falls back to the closest saved report, says so, and the run is logged as `degraded` in the Agent Console.

## Saved reports

| Report | Answers | Default period |
|---|---|---|
| Business summary | GMV, orders, active merchants, new and repeat customers and campaigns, vs the period before | 7 days |
| Top merchants by GMV | The merchants with the highest GMV ("top 5", "top 10") | 30 days |
| GMV by category | GMV, orders, average order value and share for each category | 30 days |
| GMV by city | GMV, orders and share for each city | 30 days |
| Merchants with falling GMV | Merchants whose GMV fell 30% or more vs the period before, with their account manager | 14 days |
| Merchants with no orders | Merchants with no orders in the period and the date of their last order | 7 days |
| Feature adoption by plan | Share of merchants on each plan using each feature | (not time-based) |
| Daily GMV trend | GMV, orders and active merchants for each day | 30 days |
| Account manager portfolios | Merchants, active merchants, orders and GMV per account manager | 30 days |
| Orders on campaign days | Average orders on days a campaign went out vs other days, by category | 90 days |
| Repeat customers by category | New vs repeat customers and the repeat share | 30 days |

Add a city ("in Pune", "Bangalore"), a category ("cafes", "gyms") or a period ("last 2 weeks", "this month", "yesterday") to any question to filter it.

## Safety: what the guard allows

Every query, from a saved report or from the LLM, goes through the same guard before it runs:

- **Read-only.** The reporting database is a copy of the CSVs, opened read-only. Nothing can change the source data.
- **SELECT only, one statement.** `INSERT`, `UPDATE`, `DELETE`, `DROP`, `PRAGMA`, `ATTACH` and multiple statements are refused, including writes hidden inside a `WITH`.
- **Two tables only.** Only `merchants` and `daily_metrics` can be read; SQLite's own schema tables cannot.
- **Plain functions only.** An allowlist (`SUM`, `ROUND`, `date`, `strftime`...) is enforced. Functions like `load_extension` and `randomblob` are refused.
- **No contact details.** Owner names and emails are not loaded into the reporting database at all.
- **Fixed "today".** Queries that use `'now'` or `CURRENT_DATE` are refused with a message to use the data's last day.
- **Limits.** A query is stopped after 2 seconds, and at most 200 rows are returned.

When the LLM's query is refused or fails, the error goes back to the LLM once to fix it. If the second query fails too, a saved report is used.

## The weekly email (n8n)

`GET /api/agents/report-agent/weekly` returns the report as JSON with `subject`, `text`, `html` and the data for each section. `GET /api/agents/report-agent/weekly.html` returns the same email as a web page, to check it in a browser.

To send it every Monday with the n8n in `docker-compose.yml`:

1. Run `docker compose up --build` and open n8n at http://localhost:5678.
2. Create a workflow with three nodes:
   - **Schedule Trigger:** every week, Monday, 09:00 (the compose file sets the time zone to Asia/Kolkata).
   - **HTTP Request:** method `GET`, URL `http://backend:8000/api/agents/report-agent/weekly`. (If n8n runs outside this compose file, use the backend's own address.)
   - **Send Email:** your SMTP credential; Subject `{{ $json.subject }}`; Email Format `Both`; HTML `{{ $json.html }}`; Text `{{ $json.text }}`; the team's address in To.
3. Select **Execute workflow** once to check that the email arrives, then turn the workflow on.

Each call to the weekly endpoint is logged in the Agent Console as a Report Agent run with the outcome "weekly report".

> The endpoint and the email it builds are tested. The n8n workflow itself has not been run end to end in this repository.

## Adding a saved report

1. Add a `SavedReport` to `SAVED_REPORTS` in `backend/app/agents/report_agent/reports.py`: an id, title, description, an example question, the SQL (use `:start`, `:end`, `:prev_start`, `:prev_end`, `:city`, `:category` and `:limit`), keywords with weights, and a `headline` function that writes the summary from the rows.
2. Add its example question to `test_questions_match_the_right_report` in `backend/tests/test_report_agent.py`. Every saved report is already run by `test_every_saved_report_runs_and_has_a_headline`.
3. Run `pytest`.

## Known limits

- The demo data is fixed (generated by `backend/data/generate_data.py`), so "today" is the last day of data, not the real date. To refresh it, run the generator with `--end` set to a new date and restart the backend.
- Keyword matching in rules-only mode understands one period, one city, one category and "top N" per question. Anything more specific needs the LLM.
- A chart is drawn only when the result has a text column and a numeric column with no negative values; everything is always in the table.
- The LLM summary is told to use only numbers from the rows, but read it against the table before forwarding it.
- Campaign days vs other days is a comparison of averages, not proof that campaigns cause orders.
