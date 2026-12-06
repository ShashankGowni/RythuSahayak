"""Common provider interface and result types for free cloud LLM providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class LLMResult:
    """Result of a successful LLM call."""

    provider: str
    model: str
    text: str
    # The exact backend service + API endpoint used (for evidence/transparency)
    service: str
    endpoint: str


@dataclass
class LLMAvailable:
    """A usable provider resolved from configuration."""

    provider: LLMProvider
    name: str
    model: str


class LLMUnavailable(Exception):
    """Raised when no free provider is configured or all free providers failed.

    This is never fatal to the workflow: callers catch it and continue without
    AI assistance.
    """


class LLMProvider:
    """Base class for a free-tier cloud LLM provider."""

    name: str = "base"
    # Human-readable service + endpoint, surfaced to the UI for transparency.
    service: str = "base"
    endpoint: str = ""

    def __init__(self, api_key: Optional[str], model: str):
        self.api_key = api_key
        self.model = model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def complete(self, prompt: str) -> LLMResult:  # pragma: no cover - interface
        raise NotImplementedError