# AdminZero

**Agents take the admin. Your team takes the merchants.**

AdminZero is a hub of AI agents for merchant-operations teams. Each agent takes over one repetitive internal workflow (campaign QC, reports, adoption follow-ups, onboarding data entry) so the team can spend its time on merchants instead of admin. Every run is logged and monitored, and every agent ships with a playbook for the team.

> All merchant data in this project is fictional.

## Agents

| Agent | Status | Takes over |
|---|---|---|
| **Campaign QC Agent** | ✅ Live | Line-by-line review of merchant campaigns: discount math, dates, promo codes, links, SMS length, opt-out and claims, plus LLM-rewritten copy |
| **Report Agent** | ✅ Live | Pulling and formatting reports: plain-English questions → guarded read-only SQL → summary, table, chart and CSV; 11 saved reports for rules-only mode; a weekly merchant email for n8n to send |
| Workflow Miner | Planned | Finding which manual workflows are worth automating (embeddings + clustering over task logs) |
| Adoption & Follow-up Agent | Planned | Tracking feature adoption and drafting follow-ups, with human approval (LangGraph interrupt) |
| Win-back Agent | Planned | Spotting at-risk merchants (XGBoost + SHAP) and drafting retention actions |
| Onboarding Document Agent | Planned | Typing merchant details from menus, price lists and invoices into the CRM (vision LLM) |
| Support Copilot | Planned | Answering routine merchant questions (RAG over policy docs) and escalating the rest |

Plus the **Agent Console**: runs, success rate, speed, LLM calls, tokens and outcomes for every agent.

## How the agents are built

- **Rule tools for facts, the LLM for language.** Anything checkable (math, dates, codes, limits) is a deterministic Python function. The LLM reviews wording and rewrites copy, grounded in the offer settings. When the LLM writes SQL, a guard decides what may run: read-only, SELECT only, two tables, a function allowlist, a time limit and a row cap.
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
│   │   │   ├── campaign_qc/     graph.py, rules.py, prompts.py, schemas.py, examples.py
│   │   │   └── report_agent/    graph.py, data.py (SQL guard), reports.py (saved reports), weekly.py, prompts.py
│   │   └── routers/             campaign_qc.py, report_agent.py, console.py
│   ├── data/generate_data.py    fictional merchants + 90 days of metrics
│   └── tests/
├── frontend/                    React site (Overview, Campaign QC, Report Agent, Agent Console)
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

**Docker:** `docker compose up --build` starts the backend and n8n (http://localhost:5678). To have n8n email the weekly merchant report every Monday, follow [the Report Agent playbook](docs/playbooks/report-agent.md#the-weekly-email-n8n).

## Tests

```powershell
cd backend
pytest
```

The LLM step is tested with fake clients, so tests need no API key or network.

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
- [x] Report Agent: NL-to-SQL with a SQL guard, saved reports for rules-only mode, weekly email endpoint for n8n
- [ ] Adoption & Follow-up Agent with an approval queue
- [ ] Workflow Miner
- [ ] Win-back Agent (XGBoost + SHAP)
- [ ] Onboarding Document Agent (vision)
- [ ] Support Copilot (RAG)
- [ ] Campaign QC: banner image checks with a vision model
- [ ] Postgres (Supabase) for run logs and merchant data
