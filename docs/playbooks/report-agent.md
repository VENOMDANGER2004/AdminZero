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
| Shown as | **LLM-written SQL** | **Saved report**, or **Closest saved report** when you typed a question |

When a typed question is matched to a saved report by keywords, the answer is tagged **Closest saved report** with the note "It may not answer your exact question". Check the title before you forward it: "Which day of the week has the highest GMV?" can match the business summary, which does not answer it.

If the LLM hits the demo rate limit, the agent uses the saved reports for that question and says so. If the LLM call fails, or it writes a query that is refused twice, the agent falls back to the closest saved report, says so, and the run is logged as `degraded` in the Agent Console. If the LLM declines a question (a forecast, a request to change data, or data that is not in the tables), the note gives its reason.

**Tested with a real LLM** (Gemini `gemini-2.5-flash`, `LLM_REASONING_EFFORT=low`, 17 Dec 2026): typed questions took 3 to 6 seconds and about 700 to 1,300 tokens. The results were checked against the CSV files. Requests to delete data, show owner emails or run `PRAGMA` were declined. The [README](../../README.md#try-the-report-agent-3-example-cases-step-by-step) has the questions and screenshots. On Gemini's free tier, check the per-day request limit of your model: each typed question uses 2 requests.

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

Two versions of the workflow are ready to import. Both have three nodes: a schedule (every Monday, 09:00, Asia/Kolkata), an HTTP request to the weekly endpoint, and an email step. Only the email step differs:

| File | Email step | Best for |
|---|---|---|
| [weekly-merchant-report-gmail.json](../n8n/weekly-merchant-report-gmail.json) | Gmail: you only click **Sign in with Google** | n8n cloud with a Google account (easiest) |
| [weekly-merchant-report.json](../n8n/weekly-merchant-report.json) | Send Email over SMTP: needs a server, port and password | Self-hosted n8n, or any email provider |

### Step 1: give n8n an address it can reach

| Where n8n runs | URL for the HTTP Request node |
|---|---|
| The `docker-compose.yml` in this repo | `http://backend:8000/api/agents/report-agent/weekly` (already in the file) |
| n8n cloud, with the live site | `https://admin-zero.vercel.app/api/agents/report-agent/weekly`, or your own Vercel deployment's address (best for the real Monday schedule) |
| n8n cloud, backend on your laptop | A tunnel address, see below |

n8n cloud cannot reach `localhost` on your laptop. To test from your laptop, use a free Cloudflare quick tunnel. Only expose a second copy of the backend with the LLM turned off, so nobody with the address can use your LLM quota (the weekly report needs no LLM):

```powershell
# terminal 1: a rules-only copy of the backend on port 8001
cd backend
$env:LLM_API_KEY = ""; $env:REPORT_DB_PATH = "report_data_public.db"
.venv\Scripts\python -m uvicorn app.main:app --port 8001
```

```powershell
# terminal 2: download cloudflared from https://github.com/cloudflare/cloudflared/releases, then
.\cloudflared.exe tunnel --url http://localhost:8001
```

cloudflared prints an address like `https://<random-words>.trycloudflare.com`. It changes every time you start the tunnel and stops working when you close it, so use it for testing, not for a real Monday schedule. If your own computer cannot open the address at first, wait a minute: new tunnel names take a while to reach some DNS servers. n8n cloud usually sees them straight away.

### Step 2: import and check the workflow

1. In n8n, open a new workflow, select **⋯ → Import from File** and pick one of the two files. The screenshots below show the SMTP version; the Gmail version looks the same apart from the Gmail logo on the last node.

   ![The imported workflow: Every Monday 09:00, Get weekly report, Send weekly email](../images/n8n/01-imported-workflow.jpg)

2. Open **Every Monday 09:00** to check the schedule: every week, Monday, 9am.

   ![The schedule node: Weeks, every 1 week, Monday, 9am, minute 0](../images/n8n/02-schedule-monday-9am.jpg)

3. Open **Get weekly report**, set the URL from step 1, and select **Execute step**. A green tick and one item with `subject`, `data_through`, `sections`, `text` and `html` mean n8n reached the backend.

   ![The HTTP node after Execute step: 1 item with the report subject and data_through](../images/n8n/03-http-step-output.jpg)

### Step 3: connect email and turn it on

**Gmail version:** open **Send weekly email** and select **Sign in with Google**. Pick your account and allow n8n to send email. Then type the team's address in **To**. Subject and Message are already filled in from the report, and the "sent with n8n" footer is turned off.

![The Gmail node: Sign in with Google, To still empty, Subject and Message filled from the report](../images/n8n/05-gmail-node.jpg)

If Google says the browser is not secure, open the same n8n page in your normal browser and sign in there. The credential is saved to your n8n account either way.

**SMTP version:** open **Send weekly email**. Subject, Text and HTML are already filled in from the report. Select **Connect to SMTP** and add your email account. For Gmail, use an app password, not your normal password. Then fill in **From Email** and **To Email** (the team's address).

   ![The email node: Connect to SMTP, From and To still empty, Subject, Text and HTML filled from the report](../images/n8n/04-email-node.jpg)

2. For either version, select **Execute workflow** once and check that the email arrives.
3. Select **Publish** to turn on the Monday schedule.

Each call to the weekly endpoint is logged in the Agent Console as a Report Agent run with the outcome "weekly report".

> **Tested end to end on 17 Dec 2026** with the Gmail version on n8n cloud. **Execute workflow** fetched the report from a laptop backend through a Cloudflare quick tunnel (the backend log shows n8n's request with `200 OK`). The Gmail step then sent the email, and Gmail returned a message ID. The SMTP version's email step was not tested.

The email as it arrived in Gmail (cropped to the message body):

| This week at a glance | Top 5 merchants and falling GMV |
|---|---|
| ![The received email: title, This week at a glance table](../images/n8n/06-email-received.png) | ![The received email: Top 5 merchants table and the Falling GMV section](../images/n8n/07-email-received-2.png) |

## Adding a saved report

1. Add a `SavedReport` to `SAVED_REPORTS` in `backend/app/agents/report_agent/reports.py`: an id, title, description, an example question, the SQL (use `:start`, `:end`, `:prev_start`, `:prev_end`, `:city`, `:category` and `:limit`), keywords with weights, and a `headline` function that writes the summary from the rows.
2. Add its example question to `test_questions_match_the_right_report` in `backend/tests/test_report_agent.py`. Every saved report is already run by `test_every_saved_report_runs_and_has_a_headline`.
3. Run `pytest`.

## Known limits

- The demo data is fixed (generated by `backend/data/generate_data.py`), so "today" is the last day of data, not the real date. To refresh it, run the generator with `--end` set to a new date and restart the backend.
- Keyword matching in rules-only mode understands one period, one city, one category and "top N" per question. Anything more specific needs the LLM.
- A chart is drawn only when the result has a text column and a numeric column with no negative values; everything is always in the table.
- The LLM summary is told to use only numbers from the rows, but read it against the table before forwarding it.
- Thinking models (Gemini 3.x Flash) can take 30 seconds or more per call at their default effort. Set `LLM_REASONING_EFFORT=low` in `backend/.env`.
- Campaign days vs other days is a comparison of averages, not proof that campaigns cause orders.
