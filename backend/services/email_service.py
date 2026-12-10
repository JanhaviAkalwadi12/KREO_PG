from email.message import EmailMessage
import smtplib
from typing import Dict, Optional

from backend.config import get_settings


def send_email(
    to_email: Optional[str],
    subject: str,
    body_text: str,
    attachment_bytes: Optional[bytes] = None,
    attachment_name: Optional[str] = None,
) -> Dict[str, str]:
    settings = get_settings()
    if not to_email:
        return {"status": "Skipped_Unconfigured", "detail": "Recipient email address missing."}
    if not settings.SMTP_HOST or not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        return {"status": "Skipped_Unconfigured", "detail": "SMTP credentials are not configured."}

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    if attachment_bytes and attachment_name:
        msg.add_attachment(
            attachment_bytes,
            maintype="application",
            subtype="pdf",
            filename=attachment_name,
        )

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return {"status": "Sent", "detail": "Email accepted by SMTP server."}
    except Exception as exc:
        return {"status": "Failed", "detail": str(exc)[:300]}
