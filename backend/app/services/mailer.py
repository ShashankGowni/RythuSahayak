"""Email delivery.

Uses SMTP when configured; otherwise logs the message locally so the whole
verification/reset flow works in development with zero cost.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str) -> bool:
    """Send an email. Returns True when actually delivered via SMTP."""
    if not settings.SMTP_HOST:
        if settings.DEBUG:
            logger.info(
                "DEV EMAIL (no SMTP configured)\nTo: %s\nSubject: %s\n%s",
                to,
                subject,
                body,
            )
        else:
            logger.warning("SMTP not configured; email to %s was not sent", to)
        return False

    message = EmailMessage()
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            if settings.SMTP_USE_TLS:
                server.starttls()
                server.ehlo()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(message)
        return True
    except Exception:
        logger.exception("Failed to send email to %s", to)
        return False
