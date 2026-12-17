"""AdminZero API.

Run locally from the backend folder:
    uvicorn app.main:app --reload
Then open http://localhost:8000/docs
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__, db
from .agents.campaign_qc import CampaignQCAgent
from .agents.follow_up import FollowUpAgent
from .agents.merchant_data import MerchantData
from .agents.onboarding import OnboardingAgent
from .agents.support_copilot import SupportCopilot
from .agents.win_back import WinBackAgent
from .agents.workflow_miner import WorkflowMiner
from .agents.report_agent import ReportAgent, ReportStore
from .agents.report_agent.data import DEFAULT_DATA_DIR
from .config import Settings, get_settings
from .llm import LLMClient
from .monitoring import RateLimiter
from .routers import (
    campaign_qc,
    console,
    follow_up,
    onboarding,
    report_agent,
    support_copilot,
    win_back,
    workflow_miner,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _live_link_checker(url: str) -> str | None:
    """Return a problem description if the link does not load, else None."""
    try:
        with httpx.Client(follow_redirects=True, timeout=5) as client:
            resp = client.head(url)
            if resp.status_code == 405:
                resp = client.get(url)
        return f"returned HTTP {resp.status_code}" if resp.status_code >= 400 else None
    except httpx.HTTPError:
        return "could not be reached"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    # Tables are created here and again at startup: serverless runtimes (Vercel) may not send the ASGI
    # lifespan events, and init_db is idempotent (CREATE TABLE IF NOT EXISTS).
    db.init_db(settings.database_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(settings.database_path)
        yield

    app = FastAPI(
        title="AdminZero API",
        version=__version__,
        description="AI agents that take repetitive admin work off merchant-operations teams.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    llm = LLMClient(settings)
    app.state.settings = settings
    app.state.llm = llm
    app.state.rate_limiter = RateLimiter(settings.demo_rate_limit, settings.demo_rate_window_s)
    app.state.campaign_qc = CampaignQCAgent(
        llm, live_check=_live_link_checker if settings.check_live_links else None
    )
    app.state.report_store = ReportStore(settings.report_db_path, settings.report_data_dir or DEFAULT_DATA_DIR)
    app.state.report_agent = ReportAgent(llm, app.state.report_store)
    app.state.merchant_data = MerchantData(settings.report_data_dir or DEFAULT_DATA_DIR)
    app.state.follow_up_agent = FollowUpAgent(llm, app.state.merchant_data)
    app.state.win_back_agent = WinBackAgent(llm, app.state.merchant_data)
    app.state.support_copilot = SupportCopilot(llm)
    app.state.onboarding_agent = OnboardingAgent(llm, [m.public() for m in app.state.merchant_data.all()])
    app.state.workflow_miner = WorkflowMiner(llm, [m.business_name for m in app.state.merchant_data.all()])

    @app.get("/api/health", tags=["Health"])
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "llm_enabled": llm.enabled,
            "llm_model": llm.model if llm.enabled else None,
        }

    app.include_router(campaign_qc.router)
    app.include_router(report_agent.router)
    app.include_router(follow_up.router)
    app.include_router(win_back.router)
    app.include_router(support_copilot.router)
    app.include_router(workflow_miner.router)
    app.include_router(onboarding.router)
    app.include_router(console.router)
    return app


app = create_app()
