"""Redact sensitive personal information before sending text to free-tier LLMs.

Per project rules, real farmer identity numbers and sensitive personal data must
never be sent to free-tier AI services. This module masks common Indian PII
patterns (Aadhaar, PAN, phone, email) and long digit runs so only the minimum
necessary, privacy-protected information leaves the backend.
"""

from __future__ import annotations

import re

# Aadhaar: 12 digits (optionally spaced 4-4-4)
_AADHAAR = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
# PAN: 5 letters, 4 digits, 1 letter
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE)
# Phone: 10-digit numbers (Indian mobile starting 6-9)
_PHONE = re.compile(r"\b[6-9]\d{9}\b")
# Email
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
# Generic long digit runs (6+ digits) — catch account/ID numbers
_LONG_DIGITS = re.compile(r"\b\d{6,}\b")


def redact_sensitive(text: str) -> str:
    """Return a copy of *text* with sensitive identifiers masked."""
    if not text:
        return text
    redacted = text
    redacted = _AADHAAR.sub("[REDACTED_ID]", redacted)
    redacted = _PAN.sub("[REDACTED_PAN]", redacted)
    redacted = _EMAIL.sub("[REDACTED_EMAIL]", redacted)
    redacted = _PHONE.sub("[REDACTED_PHONE]", redacted)
    redacted = _LONG_DIGITS.sub("[REDACTED_NUMBER]", redacted)
    return redacted