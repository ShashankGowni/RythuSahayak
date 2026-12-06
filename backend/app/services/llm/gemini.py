"""Google Gemini free-tier provider.

Free tier: https://aistudio.google.com/apikey (no billing / no credit card).
Uses the Generative Language REST API generateContent endpoint.
"""

from __future__ import annotations

import httpx

from app.core.config import settings
from .base import LLMProvider, LLMResult, LLMUnavailable


class GeminiProvider(LLMProvider):
    name = "gemini"
    service = "Google Gemini Developer API (free tier) via generativelanguage.googleapis.com"
    endpoint = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def complete(self, prompt: str) -> LLMResult:
        if not self.is_configured():
            raise LLMUnavailable("Gemini API key not configured")
        url = self.endpoint.format(model=self.model)
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 512},
        }
        try:
            resp = httpx.post(
                url,
                params={"key": self.api_key},
                json=payload,
                timeout=settings.LLM_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"Gemini request failed: {exc}") from exc

        if resp.status_code == 429:
            raise LLMUnavailable("Gemini free-tier quota reached (429)")
        if resp.status_code in (401, 403):
            raise LLMUnavailable("Gemini API key invalid or unauthorized")
        if resp.status_code != 200:
            raise LLMUnavailable(f"Gemini error {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMUnavailable("Gemini returned an unexpected response shape") from exc

        return LLMResult(
            provider=self.name,
            model=self.model,
            text=text.strip(),
            service=self.service,
            endpoint=url,
        )