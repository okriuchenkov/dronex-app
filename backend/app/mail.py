import logging
import smtplib
from email.message import EmailMessage

from app.settings import settings

log = logging.getLogger(__name__)


def send(to: str, subject: str, text: str) -> None:
    """Send a plain-text letter. Never raises; logs only the recipient domain and the error type."""
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.mail_from, to, subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
    except Exception as e:
        log.error("mail to %s failed: %s", to.rpartition("@")[2], type(e).__name__)
