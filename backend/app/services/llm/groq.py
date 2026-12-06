"""Groq free-tier provider (OpenAI-compatible chat completions).

Free tier: https://console.groq.com/keys (no billing / no credit card).
Only free-tier models should be configured via GROQ_MODEL.
"""

from __future__ import annotations

import httpx

from app.core.config import settings
from .base import LLMProvider, LLMResult, LLMUnavailable


class GroqProvider(LLMProvider):
    name = "groq"
    service = "Groq Cloud API (free tier) via api.groq.com"
    endpoint = "https://api.groq.com/openai/v1/chat/completions"

    def complete(self, prompt: str) -> LLMResult:
        if not self.is_configured():
            raise LLMUnavailable("Groq API key not configured")
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 512,
        }
        try:
            resp = httpx.post(
                self.endpoint,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=settings.LLM_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"Groq request failed: {exc}") from exc

        if resp.status_code == 429:
            raise LLMUnavailable("Groq free-tier quota reached (429)")
        if resp.status_code in (401, 403):
            raise LLMUnavailable("Groq API key invalid or unauthorized")
        if resp.status_code != 200:
            raise LLMUnavailable(f"Groq error {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise LLMUnavailable("Groq returned an unexpected response shape") from exc

        return LLMResult(
            provider=self.name,
            model=self.model,
            text=(text or "").strip(),
            service=self.service,
            endpoint=self.endpoint,
        )