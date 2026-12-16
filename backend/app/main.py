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
from .config import Settings, get_settings
from .llm import LLMClient
from .monitoring import RateLimiter
from .routers import campaign_qc, console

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

    @app.get("/api/health", tags=["Health"])
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "llm_enabled": llm.enabled,
            "llm_model": llm.model if llm.enabled else None,
        }

    app.include_router(campaign_qc.router)
    app.include_router(console.router)
    return app


app = create_app()
