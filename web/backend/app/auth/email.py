"""Transactional email. Dev: Mailpit (SMTP on 1025) or the console."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.settings import get_settings

log = logging.getLogger("marine.email")


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        log.warning("EMAIL (console) to=%s subject=%s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"] = s.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_user:
                smtp.starttls()
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except OSError:
        # Never fail a signup because the mail relay is down; the user can resend.
        log.exception("could not send email to %s", to)


def send_verification(to: str, token: str) -> None:
    link = f"{get_settings().frontend_origin}/verify-email/{token}"
    send_email(
        to,
        "Confirm your Marine AI email",
        f"Confirm your email address to remove the 3-analysis limit:\n\n{link}\n\n"
        "The link is valid for 48 hours.",
    )


def send_password_reset(to: str, token: str) -> None:
    link = f"{get_settings().frontend_origin}/reset-password/{token}"
    send_email(
        to,
        "Reset your Marine AI password",
        f"Someone asked to reset the password for this account.\n\n{link}\n\n"
        "The link is valid for 1 hour. If this wasn't you, ignore this email.",
    )
