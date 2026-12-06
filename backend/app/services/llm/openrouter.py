"""OpenRouter free-tier provider (OpenAI-compatible).

Free tier: https://openrouter.ai/keys
IMPORTANT: only ":free" models may be configured (enforced here). This
guarantees no paid model can ever be called.
"""

from __future__ import annotations

import httpx

from app.core.config import settings
from .base import LLMProvider, LLMResult, LLMUnavailable


class OpenRouterProvider(LLMProvider):
    name = "openrouter"
    service = "OpenRouter API (free models only) via openrouter.ai"
    endpoint = "https://openrouter.ai/api/v1/chat/completions"

    def is_configured(self) -> bool:
        # Additionally require a free-only model to be configured.
        return bool(self.api_key) and self.model.endswith(":free")

    def complete(self, prompt: str) -> LLMResult:
        if not self.api_key:
            raise LLMUnavailable("OpenRouter API key not configured")
        if not self.model.endswith(":free"):
            # Hard guard: never call a paid model.
            raise LLMUnavailable("OpenRouter model is not a free (:free) model; refusing to call")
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
            raise LLMUnavailable(f"OpenRouter request failed: {exc}") from exc

        if resp.status_code == 429:
            raise LLMUnavailable("OpenRouter free-tier quota reached (429)")
        if resp.status_code in (401, 403):
            raise LLMUnavailable("OpenRouter API key invalid or unauthorized")
        if resp.status_code != 200:
            raise LLMUnavailable(f"OpenRouter error {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise LLMUnavailable("OpenRouter returned an unexpected response shape") from exc

        return LLMResult(
            provider=self.name,
            model=self.model,
            text=(text or "").strip(),
            service=self.service,
            endpoint=self.endpoint,
        )