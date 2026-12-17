"""Thin wrapper over any OpenAI-compatible chat API, returning parsed JSON."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .config import Settings


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    data: dict[str, Any]
    tokens_in: int = 0
    tokens_out: int = 0


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, tolerating code fences or extra prose."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMError("Model did not return JSON") from None
        try:
            data = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMError(f"Model returned invalid JSON: {exc}") from None
    if not isinstance(data, dict):
        raise LLMError("Model returned JSON that is not an object")
    return data


class LLMClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        if settings.llm_enabled:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                timeout=settings.llm_timeout_s,
                max_retries=1,
            )

    @property
    def enabled(self) -> bool:
        return self._client is not None

    @property
    def model(self) -> str:
        return self.settings.llm_model

    def chat_json(self, system: str, user: str, temperature: float = 0.2,
                  images: list[str] | None = None) -> LLMResponse:
        """Ask for a JSON object. `images` are data URLs (data:image/png;base64,...) for vision models."""
        if not self._client:
            raise LLMError("LLM is not configured (set LLM_API_KEY)")
        from openai import BadRequestError, OpenAIError

        content: Any = user
        if images:
            content = [{"type": "text", "text": user}] + [
                {"type": "image_url", "image_url": {"url": url}} for url in images
            ]
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        kwargs: dict[str, Any] = {"model": self.model, "messages": messages, "temperature": temperature}
        extras: dict[str, Any] = {"response_format": {"type": "json_object"}}
        if self.settings.llm_reasoning_effort.strip():
            extras["reasoning_effort"] = self.settings.llm_reasoning_effort.strip()
        try:
            try:
                resp = self._client.chat.completions.create(**kwargs, **extras)
            except BadRequestError:
                # Some providers or models do not support JSON mode or reasoning_effort;
                # the prompt still asks for JSON.
                resp = self._client.chat.completions.create(**kwargs)
        except OpenAIError as exc:
            raise LLMError(f"LLM call failed: {type(exc).__name__}") from exc

        content = (resp.choices[0].message.content or "") if resp.choices else ""
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            data=parse_json_object(content),
            tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
            tokens_out=getattr(usage, "completion_tokens", 0) or 0,
        )
