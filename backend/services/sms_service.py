from typing import Dict, Optional
import httpx

from backend.config import get_settings


def send_sms_message(to_mobile: Optional[str], message_text: str) -> Dict[str, str]:
    settings = get_settings()
    if not to_mobile:
        return {"status": "Skipped_Unconfigured", "detail": "Recipient mobile missing."}
    if not settings.SMS_PROVIDER_URL or not settings.SMS_API_KEY:
        return {"status": "Skipped_Unconfigured", "detail": "SMS gateway credentials are not configured."}

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                settings.SMS_PROVIDER_URL,
                headers={"Authorization": f"Bearer {settings.SMS_API_KEY}"},
                json={
                    "to": to_mobile,
                    "sender_id": settings.SMS_SENDER_ID,
                    "message": message_text[:480],
                },
            )
            if 200 <= resp.status_code < 300:
                return {"status": "Sent", "detail": "SMS accepted by provider."}
            return {"status": "Failed", "detail": f"SMS error {resp.status_code}"}
    except Exception as exc:
        return {"status": "Failed", "detail": str(exc)[:300]}
