"""Email delivery. Uses SMTP when configured, otherwise logs a clear notice."""
from __future__ import annotations

import smtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("pickwise.mailer")
settings = get_settings()


def smtp_configured() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_USERNAME and settings.SMTP_PASSWORD)


def send_email(to_email: str, subject: str, body: str) -> dict:
    if not smtp_configured():
        logger.info("SMTP not configured; email to %s not sent. Subject: %s", to_email, subject)
        return {"sent": False, "reason": "smtp_not_configured"}
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)  # type: ignore[arg-type]
            server.send_message(msg)
        return {"sent": True}
    except Exception as exc:  # noqa: BLE001 - email failure must not break the request
        logger.warning("Email send failed: %s", exc)
        return {"sent": False, "reason": "smtp_error", "error": str(exc)[:200]}
