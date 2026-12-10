from typing import Dict, Optional
import httpx

from backend.config import get_settings


def send_whatsapp_message(to_mobile: Optional[str], message_text: str) -> Dict[str, str]:
    settings = get_settings()
    if not to_mobile:
        return {"status": "Skipped_Unconfigured", "detail": "Recipient mobile number missing."}
    if not settings.WHATSAPP_API_TOKEN or not settings.WHATSAPP_PHONE_NUMBER_ID:
        return {
            "status": "Skipped_Unconfigured",
            "detail": "WhatsApp Business API credentials are not configured.",
        }

    digits = "".join(ch for ch in to_mobile if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits

    url = f"https://graph.facebook.com/v19.0/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {settings.WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": digits,
        "type": "text",
        "text": {"body": message_text[:1024]},
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if 200 <= resp.status_code < 300:
                data = resp.json()
                msg_id = (data.get("messages") or [{}])[0].get("id", "")
                return {"status": "Sent", "provider_message_id": msg_id, "detail": "Delivered to WhatsApp API."}
            return {"status": "Failed", "detail": f"WhatsApp API error {resp.status_code}: {resp.text[:200]}"}
    except Exception as exc:
        return {"status": "Failed", "detail": str(exc)[:300]}
