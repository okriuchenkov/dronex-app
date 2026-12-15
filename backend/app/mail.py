import logging
import json
import smtplib
import urllib.request
from email.message import EmailMessage

from app.settings import settings

log = logging.getLogger(__name__)


def send(to: str, subject: str, text: str) -> None:
    """Send a plain-text letter. Never raises; logs only the recipient domain and the error type."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
    msg.set_content(text)
    try:
        if settings.resend_api_key:  # Render Free blocks outgoing SMTP: production sends over Resend's HTTP API
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                json.dumps({"from": settings.mail_from, "to": [to], "subject": subject, "text": text}).encode(),
                {"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json", "User-Agent": "dronex/1.0"},
            )
            urllib.request.urlopen(req, timeout=10).close()
            return
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except Exception as e:
        log.error("mail to %s failed: %s", to.rpartition("@")[2], type(e).__name__)
