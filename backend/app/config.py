"""App settings, read from environment variables or a .env file."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


# Vercel's filesystem is read-only except /tmp. /tmp belongs to one function instance and is emptied on a
# cold start, so on Vercel the run log, outbox and onboarding queue are temporary (fine for a demo).
_WRITABLE = "/tmp/" if os.environ.get("VERCEL") else ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "AdminZero"

    # Any OpenAI-compatible endpoint works (Gemini, Groq, OpenAI, Ollama...).
    # With no key, agents run their rule-based steps only ("rules-only mode").
    llm_api_key: str = ""
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-2.5-flash"
    llm_timeout_s: float = 30.0
    # Optional: "low", "medium" or "high" for models that think before answering (Gemini, OpenAI o-series).
    # "low" keeps Gemini Flash fast enough for interactive use. Empty = provider default. Providers that do
    # not support it are retried without it (see llm.py).
    llm_reasoning_effort: str = "low"

    database_path: str = f"{_WRITABLE}adminzero.db"
    # Report Agent: read-only copy of data/merchants.csv and data/daily_metrics.csv, rebuilt at startup.
    report_db_path: str = f"{_WRITABLE}report_data.db"
    report_data_dir: str = ""  # empty = backend/data
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Public-demo protection: LLM-backed runs allowed per visitor IP per window.
    demo_rate_limit: int = 20
    demo_rate_window_s: int = 600

    # Campaign QC: send a request to each link to confirm it loads (off by default).
    check_live_links: bool = False

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
