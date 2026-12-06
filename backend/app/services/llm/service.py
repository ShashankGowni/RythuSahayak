"""Free-only LLM orchestration service.

Resolves a primary free provider and an optional verified-free secondary
provider from configuration, sends a prompt to the primary, and on failure
(quota / error) tries the secondary *only if it is a verified free provider*.
If both fail, raises LLMUnavailable so the caller can continue without AI.

No paid fallback is ever attempted. No local LLM is ever used.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from app.core.config import settings
from .base import LLMProvider, LLMResult, LLMAvailable, LLMUnavailable
from .gemini import GeminiProvider
from .groq import GroqProvider
from .openrouter import OpenRouterProvider
from .redaction import redact_sensitive

logger = logging.getLogger(__name__)


def _build_provider(name: str) -> Optional[LLMProvider]:
    name = (name or "none").lower()
    if name == "gemini":
        return GeminiProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
    if name == "groq":
        return GroqProvider(settings.GROQ_API_KEY, settings.GROQ_MODEL)
    if name == "openrouter":
        return OpenRouterProvider(settings.OPENROUTER_API_KEY, settings.OPENROUTER_MODEL)
    return None


class LLMService:
    def __init__(self):
        self._providers: List[LLMProvider] = []
        self._rebuild()

    def _rebuild(self):
        providers: List[LLMProvider] = []
        primary = _build_provider(settings.LLM_PRIMARY_PROVIDER)
        if primary:
            providers.append(primary)
        secondary = _build_provider(settings.LLM_SECONDARY_PROVIDER)
        # Avoid duplicate provider instances (same name) as fallback.
        if secondary and all(p.name != secondary.name for p in providers):
            providers.append(secondary)
        self._providers = providers

    def configured_providers(self) -> List[LLMAvailable]:
        """Return the list of configured (key present) free providers."""
        out: List[LLMAvailable] = []
        for p in self._providers:
            if p.is_configured():
                out.append(LLMAvailable(provider=p, name=p.name, model=p.model))
        return out

    def is_available(self) -> bool:
        if not settings.LLM_ENABLED:
            return False
        return len(self.configured_providers()) > 0

    def complete(self, prompt: str) -> LLMResult:
        """Send *prompt* to the primary free provider, falling back to a
        verified-free secondary. Raises LLMUnavailable if none succeed."""
        if not settings.LLM_ENABLED:
            raise LLMUnavailable("LLM disabled by configuration (LLM_ENABLED=false)")

        # Redact sensitive data before any external request.
        safe_prompt = redact_sensitive(prompt)
        if len(safe_prompt) > settings.LLM_MAX_INPUT_CHARS:
            safe_prompt = safe_prompt[: settings.LLM_MAX_INPUT_CHARS]

        configured = [p for p in self._providers if p.is_configured()]
        if not configured:
            raise LLMUnavailable(
                "No free LLM provider configured (set GEMINI_API_KEY / GROQ_API_KEY / "
                "OPENROUTER_API_KEY in backend .env)"
            )

        last_error: Optional[Exception] = None
        for provider in configured:
            try:
                result = provider.complete(safe_prompt)
                logger.info(
                    "LLM call succeeded via %s (model=%s)", provider.name, provider.model
                )
                return result
            except LLMUnavailable as exc:
                last_error = exc
                logger.warning(
                    "Free LLM provider %s unavailable: %s", provider.name, exc
                )
                continue

        raise LLMUnavailable(
            f"All free LLM providers failed; AI unavailable. Last error: {last_error}"
        )


def build_prompt(instruction: str, context: dict) -> str:
    """Build a compact, structured prompt from an instruction and context dict."""
    lines = [instruction.strip(), ""]
    for key, value in context.items():
        if value is None:
            continue
        lines.append(f"{key}: {value}")
    lines.append("")
    lines.append(
        "Respond with concise, structured advisory notes for a government officer. "
        "Do not make a final decision; the human officer decides."
    )
    return "\n".join(lines)


llm_service = LLMService()