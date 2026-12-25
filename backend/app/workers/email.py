"""Account emails and the SMTP gateway that sends them."""

import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import get_settings


def build_account_email(kind: str, to: str, name: str, token: str) -> EmailMessage:
    s = get_settings()
    query = urlencode({"token": token})
    if kind == "invitation":
        subject = "Your OutageNet invitation"
        body = (
            f"Your colony office has invited you to join OutageNet. Open this link to create your account:\n\n"
            f"{s.invitation_link}?{query}\n\nThe link works once and expires after {s.invitation_hours} hours."
        )
    elif kind == "password_reset":
        subject = "Reset your OutageNet password"
        body = (
            f"Open this link to set a new password:\n\n{s.password_reset_link}?{query}\n\n"
            f"The link works once and expires after {s.password_reset_minutes} minutes. "
            "If you did not ask for it, you can ignore this email."
        )
    else:
        raise ValueError(f"unknown email kind: {kind}")
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, s.email_from, to
    message.set_content(f"Hello {name},\n\n{body}\n\nOutageNet")
    return message


def send_email(message: EmailMessage) -> None:
    s = get_settings()
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        if s.smtp_starttls:
            smtp.starttls()
        if s.smtp_username:
            smtp.login(s.smtp_username, s.smtp_password)
        smtp.send_message(message)
