"""Free-only cloud LLM provider architecture.

Design rules (strict project requirement):
- Only free-tier cloud APIs are ever called.
- No local LLM, no model weights, no Ollama.
- No paid fallback: if the primary free provider fails or is out of quota,
  only a *verified free* secondary provider is tried. Otherwise AI is reported
  unavailable and the workflow continues normally.
- API keys live only in backend environment variables.
"""

from .base import LLMProvider, LLMResult, LLMAvailable, LLMUnavailable
from .redaction import redact_sensitive
from .service import llm_service, build_prompt

__all__ = [
    "LLMProvider",
    "LLMResult",
    "LLMAvailable",
    "LLMUnavailable",
    "redact_sensitive",
    "llm_service",
    "build_prompt",
]