"""Vercel entry point: the FastAPI backend as one Python serverless function.

vercel.json rewrites every /api/* request to this function. The FastAPI routes already start with /api,
and Vercel passes the original path through, so the app sees /api/health, /api/agents/..., and so on.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402,F401  Vercel serves this ASGI app
