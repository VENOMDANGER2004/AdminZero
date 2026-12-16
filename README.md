# AdminZero

**Agents take the admin. Your team takes the merchants.**

AdminZero is a hub of AI agents for merchant-operations teams. Each agent takes over one repetitive internal workflow (campaign QC, reports, adoption follow-ups, onboarding data entry) so the team can spend its time on merchants instead of admin. Every run is logged and monitored, and every agent ships with a playbook for the team.

> All merchant data in this project is fictional.

## Agents

| Agent | Status | Takes over |
|---|---|---|
| **Campaign QC Agent** | ✅ Live | Line-by-line review of merchant campaigns: discount math, dates, promo codes, links, SMS length, opt-out and claims, plus LLM-rewritten copy |
| Workflow Miner | Planned | Finding which manual workflows are worth automating (embeddings + clustering over task logs) |
| Report Agent | Planned | Pulling and formatting reports: plain-English questions → SQL → scheduled reports via n8n |
| Adoption & Follow-up Agent | Planned | Tracking feature adoption and drafting follow-ups, with human approval (LangGraph interrupt) |
| Win-back Agent | Planned | Spotting at-risk merchants (XGBoost + SHAP) and drafting retention actions |
| Onboarding Document Agent | Planned | Typing merchant details from menus, price lists and invoices into the CRM (vision LLM) |
| Support Copilot | Planned | Answering routine merchant questions (RAG over policy docs) and escalating the rest |

Plus the **Agent Console**: runs, success rate, speed, LLM calls, tokens and outcomes for every agent.

## How the agents are built

- **Rule tools for facts, the LLM for language.** Anything checkable (math, dates, codes, limits) is a deterministic Python function. The LLM reviews wording and rewrites copy, grounded in the offer settings.
- **Graceful degradation.** With no API key, a rate limit or an LLM error, agents still return their rule-based results, and the run is logged as `degraded`.
- **Any OpenAI-compatible LLM.** Gemini, Groq, OpenAI or a local Ollama model, set in `.env`.
- **Every run is monitored.** Time, status, outcome and token use go to the Agent Console.
- **Documented for the team.** See [docs/playbooks](docs/playbooks).

## Tech stack

Python · FastAPI · LangGraph · OpenAI-compatible LLM API · SQLite · Pydantic · pytest · React (Vite) · Docker · n8n

## Project structure

```
AdminZero/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app
│   │   ├── config.py            settings from .env
│   │   ├── llm.py               OpenAI-compatible client, JSON parsing
│   │   ├── monitoring.py        run tracking + demo rate limiter
│   │   ├── db.py                SQLite run log
│   │   ├── agents/
│   │   │   ├── __init__.py      agent registry
│   │   │   └── campaign_qc/     graph.py, rules.py, prompts.py, schemas.py, examples.py
│   │   └── routers/             campaign_qc.py, console.py
│   ├── data/generate_data.py    fictional merchants + 90 days of metrics
│   └── tests/
├── frontend/                    React site (Overview, Campaign QC, Agent Console)
├── docs/playbooks/              how the team uses each agent
└── docker-compose.yml           backend + n8n
```

## Run it locally (Windows)

You need Python 3.10+ and Node.js 20.19+.

**Backend** (PowerShell, from the project folder):

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs. If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

The backend runs in rules-only mode until you add `LLM_API_KEY` to `backend\.env`.

**Frontend** (a second terminal):

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open http://localhost:5173.

**macOS / Linux:** same steps, with `python3 -m venv .venv`, `source .venv/bin/activate` and `cp` instead of `copy`.

**Docker:** `docker compose up --build` starts the backend and n8n (http://localhost:5678).

## Tests

```powershell
cd backend
pytest
```

The LLM step is tested with fake clients, so tests need no API key or network.

## Manual testing: steps, cases and observations

These are hand tests of the running app in rules-only mode (no `LLM_API_KEY`), done on Windows with Python 3.10 and Node 26. The first round found three rule bugs; they are fixed (see [Issues found and fixed](#issues-found-and-fixed)) and the tables show the results after the fixes. All 29 pytest tests pass.

### Steps

1. Start the backend and frontend (see [Run it locally](#run-it-locally-windows)).
2. Open http://localhost:5173. The sidebar should show **Backend online · rules-only mode**.
3. **In the browser:** open **Campaign QC Agent**, click one of the three example buttons, then **Run QC**. Read the verdict and the list of checks.
4. **All cases at once:** with the backend running, from `backend/`:
   ```powershell
   .venv\Scripts\python -X utf8 scripts\try_cases.py
   ```
   [`scripts/try_cases.py`](backend/scripts/try_cases.py) posts every case below to `/api/agents/campaign-qc/run` and prints the verdict and each failed or warned check. Dates are relative to today, so the results are the same on any day.
5. Open **Agent Console** and check that every run appears, with the right totals and outcome counts.

### Built-in examples

| Example | Verdict | Score | What the agent caught |
|---|---|---|---|
| Clean WhatsApp offer | ✅ approved | 100 | Nothing; all 11 checks pass |
| Broken SMS blast | ⛔ blocked | 0 | 5 fails: `{name}` placeholder left in, copy says 30% but offer is 25%, ₹2,000 − 25% is ₹1,500 not ₹1,600, wrong end date, code FIT20 vs FIT25. 5 warns: ₹ and 💪 force Unicode (3 SMS segments), bit.ly shortener (DLT risk), no opt-out, no T&C, "GUARANTEED" + ALL CAPS + "!!" |
| Expired email campaign | ⛔ blocked | 42 | Offer already ended, no unsubscribe link (fails); 88-character subject (warn) |

### Custom cases

Base case: an SMS for "Chai Point Cafe", 10% off, ₹100 → ₹90, code CHAI10, valid for 5 days, with T&C and "Reply STOP". Each case changes one thing.

| # | Case | Verdict | Score | Observation | Correct? |
|---|---|---|---|---|---|
| A1 | Clean SMS (control) | approved | 100 | All 10 checks pass | ✅ |
| A2 | Message padded to 450 characters | needs review | 92 | "GSM-7, 450 characters, 3 SMS segments… costs 3×" | ✅ |
| A3 | Flat ₹20 off but final price still ₹90 | blocked | 75 | "₹100 with ₹20 off is ₹80, not ₹90" | ✅ |
| A4 | End date before start date | blocked | 75 | "Start date … is after the end date …" | ✅ |
| A5 | Offer starts in 30 days | approved | 100 | Scheduled offers are allowed | ✅ |
| A6 | No opt-out, no T&C, "BEST", "100% GUARANTEED!" | needs review | 76 | Warns for opt-out, T&C and the word "guaranteed". Only 2 caps words remain once CHAI10 is not counted, so no caps warning | ✅ (fixed, issue 2) |
| A7 | Promo code removed from the copy | blocked | 75 | "Promo code CHAI10 is set up but missing from the copy" | ✅ |
| A8 | Copy signed "Brew House" instead of Chai Point Cafe | needs review | 92 | "'Chai Point Cafe' is not named… The copy opens with 'Brew House:', which is not this merchant's name." | ✅ (fixed, issue 1) |
| A9 | WhatsApp with an `http://` link | needs review | 92 | "uses http, which browsers mark as not secure" | ✅ |
| A10 | Store-opening announcement, no discount | approved | 100 | Dates checked for validity only; no offer, so no end date needed in the copy | ✅ (fixed, issue 3) |
| A11 | Two caps words ("BEST", "GREAT") + "Reply STOP" | approved | 100 | CHAI10 and STOP are no longer counted as shouting | ✅ (fixed, issue 2) |
| B1 | Empty message | HTTP 422 | n/a | "String should have at least 1 character" | ✅ |
| B2 | Discount of −5 | HTTP 422 | n/a | "Input should be greater than or equal to 0" | ✅ |
| B3 | Channel "telegram" | HTTP 422 | n/a | "Input should be 'sms', 'whatsapp' or 'email'" | ✅ |

**Agent Console:** every valid run was logged with status `success`, about 1 ms each and 0 LLM calls. The Approved / Needs Review / Blocked bars matched the verdicts returned. Invalid requests (B1–B3) are rejected before a run starts, so they are not logged. No errors appeared in the browser console, and the "Soon" agent pages load their placeholder text.

### Issues found and fixed

All three are fixed in [`rules.py`](backend/app/agents/campaign_qc/rules.py), with tests in [`test_campaign_rules.py`](backend/tests/test_campaign_rules.py). Six of the new tests fail on the old code. The other two guard against overcorrecting.

| # | Problem (before) | Fix |
|---|---|---|
| 1 | **Merchant-name check was easy to fool** (`check_merchant_name`). One distinctive word of the name anywhere in the copy was enough, even inside the promo code (CHAI10 contains "chai") or as a product word ("all chai"). Copy signed by a different brand was approved. | The promo code, `code …` mentions and links are ignored. Name words must match as whole words, and when the name has two or more distinctive words, at least two must appear ("Chai Point" passes; "all chai" does not). The full name in any spacing or case still passes ("CHAI POINT CAFE", "Peak Fit" for PeakFit). If the copy opens with a sender label such as "Brew House:", the warning names it. |
| 2 | **ALL-CAPS check counted words that should be exempt** (`check_claims_and_tone`). Codes were split into letters, so CHAI10 counted as "CHAI", and "STOP" in the required opt-out line was counted too. | Letter-and-digit tokens such as CHAI10 stay whole and are skipped as codes. STOP and UNSUBSCRIBE are exempt. Three real caps words still warn. |
| 3 | **Non-offer messages got offer-date warnings** (`check_dates`). An announcement with no discount or code was told the copy did not show when "the offer" ends. Dates in it (an opening day) were compared against the end date. | With no discount and no promo code, the copy is not checked for an end date. The date range itself is still checked: a start after the end, or a campaign that already ended, still fails. |

Not tested here: the LLM language review and rewrite (needs `LLM_API_KEY`), live link checking (`CHECK_LIVE_LINKS=true`) and the Docker/n8n setup.

## Deploy

**Backend on Render:** New → Web Service → connect this repo.
- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Environment: `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, and `CORS_ORIGINS=https://<your-site>.vercel.app`

**Frontend on Vercel:** import this repo.
- Root directory: `frontend` (framework: Vite)
- Environment: `VITE_API_URL=https://<your-backend>.onrender.com`

Free backends sleep when idle; the site shows "Waking up the backend…" and retries. The SQLite run log resets on redeploy, which is fine for a demo (moving it to Postgres is on the roadmap).

## Roadmap

- [x] Agent hub, run monitoring, Agent Console
- [x] Campaign QC Agent (rules + LLM review), playbook, tests
- [x] Fictional merchant dataset generator
- [ ] Report Agent: NL-to-SQL with tool calling + n8n weekly email
- [ ] Adoption & Follow-up Agent with an approval queue
- [ ] Workflow Miner
- [ ] Win-back Agent (XGBoost + SHAP)
- [ ] Onboarding Document Agent (vision)
- [ ] Support Copilot (RAG)
- [ ] Campaign QC: banner image checks with a vision model
- [ ] Postgres (Supabase) for run logs and merchant data
