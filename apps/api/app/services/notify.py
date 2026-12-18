"""Email. With EMAIL_BACKEND=memory (tests), messages go to OUTBOX instead of SMTP."""

import smtplib
from email.message import EmailMessage

from app.config import get_settings

OUTBOX: list[EmailMessage] = []


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, to, subject
    msg.set_content(body)
    if s.email_backend == "memory":
        OUTBOX.append(msg)
        return
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        smtp.send_message(msg)
