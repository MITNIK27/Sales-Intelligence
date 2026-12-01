"""Sending the alert emails. Plain text, standard library only. Nothing about a company, a
contact or a key ever goes into one: they say what is wrong with the system and since when."""

import logging
import smtplib
from email.message import EmailMessage
from typing import Literal

from app.core.config import Settings

logger = logging.getLogger(__name__)

SendResult = Literal["sent", "skipped", "failed"]


def email_configured(settings: Settings) -> bool:
    return bool(settings.smtp_host and settings.alert_recipients)


def send_email(settings: Settings, subject: str, body: str) -> SendResult:
    """ "skipped" when no mail server or no address is set (nothing to retry), "failed" when the
    server could not be reached or refused (worth trying again at the next check)."""
    if not email_configured(settings):
        return "skipped"
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from or settings.smtp_user or "sales-intelligence@localhost"
    message["To"] = ", ".join(settings.alert_recipients)
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # The reason, never the settings: the password is not in the message of these errors.
        logger.warning("could not send the alert email: %s", type(exc).__name__)
        return "failed"
    return "sent"
