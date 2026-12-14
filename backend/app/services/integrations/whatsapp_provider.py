"""WhatsApp Business Cloud API notification provider."""

from typing import Optional
import httpx

from app.core.config import Settings
from app.models import NotificationItem


class WhatsAppBusinessProvider:
    name = "whatsapp"

    def __init__(self, settings: Settings, default_recipient: str = "") -> None:
        self._settings = settings
        self._default_recipient = default_recipient

    @property
    def configured(self) -> bool:
        return bool(
            self._settings.whatsapp_access_token
            and self._settings.whatsapp_phone_number_id
            and self._default_recipient
        )

    def send(self, item: NotificationItem) -> tuple[bool, Optional[str]]:
        if not self._settings.whatsapp_access_token or not self._settings.whatsapp_phone_number_id:
            return (
                False,
                "WhatsApp Business API credentials (WHATSAPP_ACCESS_TOKEN, WHATSAPP_PHONE_NUMBER_ID) are not configured.",
            )
        if not self._default_recipient:
            return False, "No WhatsApp recipient phone number configured."

        url = f"https://graph.facebook.com/v20.0/{self._settings.whatsapp_phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": self._default_recipient,
            "type": "text",
            "text": {"body": f"{item.title}: {item.message}"},
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                res = client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self._settings.whatsapp_access_token}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                if res.status_code not in (200, 201):
                    return False, f"WhatsApp API error ({res.status_code})"
                return True, None
        except Exception as exc:
            return False, str(exc)
