"""SMS delivery for phone OTPs.

Uses Twilio when configured; otherwise logs the OTP locally. In DEMO_MODE the
API also returns the OTP so the flow can be tested without an SMS provider.
"""

from __future__ import annotations

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def send_sms(to: str, body: str) -> bool:
    sid = settings.TWILIO_ACCOUNT_SID
    token = settings.TWILIO_AUTH_TOKEN
    sender = settings.TWILIO_FROM_NUMBER
    if not (sid and token and sender):
        logger.info("DEV SMS (no Twilio configured)\nTo: %s\n%s", to, body)
        return False

    try:
        response = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            auth=(sid, token),
            data={"From": sender, "To": to, "Body": body},
            timeout=15,
        )
        if response.status_code >= 300:
            logger.warning("Twilio error %s: %s", response.status_code, response.text[:200])
            return False
        return True
    except httpx.HTTPError:
        logger.exception("Failed to send SMS to %s", to)
        return False
