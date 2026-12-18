"""Send a test email to the local catcher (Mailpit): uv run python -m app.scripts.send_test_email"""

import smtplib
from email.message import EmailMessage

from app.config import get_settings

if __name__ == "__main__":
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.mail_from, "test@example.org", "GTC local email test"
    msg.set_content("If you can read this in Mailpit, local email works.")
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        smtp.send_message(msg)
    print(f"sent via {s.smtp_host}:{s.smtp_port}")
