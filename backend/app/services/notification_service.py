"""Provider-based notification service with quiet hours and retry tracking."""

from dataclasses import asdict
from datetime import datetime
from typing import Dict, List, Optional, Protocol
from fastapi import HTTPException

from app.models import NotificationItem
from app.repositories.interfaces import NotificationRepository
from app.schemas.modules import NotificationCreate, NotificationPreferencesUpdate


class NotificationChannelProvider(Protocol):
    name: str
    configured: bool

    def send(self, item: NotificationItem) -> tuple[bool, Optional[str]]: ...


class InAppNotificationProvider:
    name = "in_app"
    configured = True

    def send(self, item: NotificationItem) -> tuple[bool, Optional[str]]:
        return True, None


class DesktopNotificationProvider:
    name = "desktop"
    configured = True

    def send(self, item: NotificationItem) -> tuple[bool, Optional[str]]:
        # Delivered via Electron / desktop polling or IPC stream when desktop client is active
        return True, None


class UnconfiguredExternalProvider:
    def __init__(self, name: str, reason: str) -> None:
        self.name = name
        self.configured = False
        self._reason = reason

    def send(self, item: NotificationItem) -> tuple[bool, Optional[str]]:
        return False, self._reason


def _in_quiet_hours(prefs: Dict) -> bool:
    if not prefs.get("quiet_hours_enabled"):
        return False
    now_hhmm = datetime.now().strftime("%H:%M")
    start = prefs.get("quiet_hours_start", "22:00")
    end = prefs.get("quiet_hours_end", "07:00")
    if start <= end:
        return start <= now_hhmm <= end
    return now_hhmm >= start or now_hhmm <= end


class NotificationService:
    def __init__(
        self,
        repo: NotificationRepository,
        providers: Optional[Dict[str, NotificationChannelProvider]] = None,
    ) -> None:
        self._repo = repo
        self._providers: Dict[str, NotificationChannelProvider] = providers or {
            "in_app": InAppNotificationProvider(),
            "desktop": DesktopNotificationProvider(),
            "email": UnconfiguredExternalProvider(
                "email",
                "Email notifications require Gmail/SMTP integration (Phase 8).",
            ),
            "whatsapp": UnconfiguredExternalProvider(
                "whatsapp",
                "WhatsApp Business integration is not configured yet (Phase 8).",
            ),
        }

    def set_provider(self, channel: str, provider: NotificationChannelProvider) -> None:
        self._providers[channel] = provider

    def get_channel_status(self) -> List[dict]:
        return [
            {"channel": name, "configured": prov.configured}
            for name, prov in self._providers.items()
        ]

    def list_notifications(
        self, user_id: str, *, unread_only: bool = False, category: Optional[str] = None
    ) -> List[dict]:
        items = self._repo.list_notifications(user_id)
        if unread_only:
            items = [n for n in items if not n.is_read]
        if category:
            items = [n for n in items if n.category == category]
        items.sort(key=lambda n: n.created_at, reverse=True)
        return [asdict(n) for n in items]

    def create_notification(self, user_id: str, data: NotificationCreate) -> dict:
        prefs = self._repo.get_preferences(user_id)
        item = NotificationItem(
            user_id=user_id,
            title=data.title.strip(),
            message=data.message.strip(),
            category=data.category,
            channel=data.channel,
            scheduled_for=data.scheduled_for,
            status="scheduled" if data.scheduled_for else "delivered",
            is_read=False,
        )

        if not data.scheduled_for:
            self._deliver_item(item, prefs)

        return asdict(self._repo.save_notification(item))

    def _deliver_item(self, item: NotificationItem, prefs: Dict) -> None:
        if _in_quiet_hours(prefs) and item.channel != "in_app":
            item.status = "scheduled"
            item.error_message = "Deferred during configured quiet hours."
            return

        pref_key = f"{item.channel}_enabled"
        if not prefs.get(pref_key, True):
            item.status = "failed"
            item.error_message = f"Channel '{item.channel}' is disabled in preferences."
            return

        provider = self._providers.get(item.channel)
        if not provider:
            item.status = "failed"
            item.error_message = f"No provider registered for '{item.channel}'."
            return

        ok, err = provider.send(item)
        if ok:
            item.status = "delivered"
            item.error_message = None
        else:
            item.status = "failed"
            item.error_message = err or "Delivery failed."

    def retry_notification(self, user_id: str, notification_id: str) -> dict:
        item = self._repo.get_notification(user_id, notification_id)
        if not item:
            raise HTTPException(status_code=404, detail="Notification not found.")
        prefs = self._repo.get_preferences(user_id)
        item.retry_count += 1
        self._deliver_item(item, prefs)
        return asdict(self._repo.save_notification(item))

    def mark_read(self, user_id: str, notification_id: str) -> dict:
        item = self._repo.get_notification(user_id, notification_id)
        if not item:
            raise HTTPException(status_code=404, detail="Notification not found.")
        item.is_read = True
        return asdict(self._repo.save_notification(item))

    def mark_all_read(self, user_id: str) -> int:
        items = self._repo.list_notifications(user_id)
        updated = 0
        for item in items:
            if not item.is_read:
                item.is_read = True
                self._repo.save_notification(item)
                updated += 1
        return updated

    def get_preferences(self, user_id: str) -> dict:
        return self._repo.get_preferences(user_id)

    def update_preferences(
        self, user_id: str, data: NotificationPreferencesUpdate
    ) -> dict:
        return self._repo.save_preferences(user_id, data.model_dump())
