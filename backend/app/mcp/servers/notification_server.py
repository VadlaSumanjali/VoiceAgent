"""Notification MCP Server exposing alerts, reminders, and preferences."""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from app.schemas.modules import NotificationCreate, NotificationPreferencesUpdate
from app.services.notification_service import NotificationService


def build_notification_mcp_server(
    notification_service: NotificationService, default_user_id: str = "local-user"
) -> MCPServer:
    server = MCPServer("notification-mcp-server")

    @server.tool(description="Create and deliver an immediate notification.")
    def create_notification(
        title: str,
        message: str,
        category: str = "system",
        channel: str = "in_app",
        user_id: str = default_user_id,
    ) -> dict:
        return notification_service.create_notification(
            user_id,
            NotificationCreate(
                title=title,
                message=message,
                category=category,  # type: ignore[arg-type]
                channel=channel,  # type: ignore[arg-type]
            ),
        )

    @server.tool(description="Schedule a future reminder notification for an ISO-8601 timestamp.")
    def schedule_notification(
        title: str,
        message: str,
        scheduled_for: str,
        category: str = "task",
        channel: str = "in_app",
        user_id: str = default_user_id,
    ) -> dict:
        return notification_service.create_notification(
            user_id,
            NotificationCreate(
                title=title,
                message=message,
                category=category,  # type: ignore[arg-type]
                channel=channel,  # type: ignore[arg-type]
                scheduled_for=scheduled_for,
            ),
        )

    @server.tool(description="List notifications, optionally filtering to unread only.")
    def get_notifications(
        unread_only: bool = False,
        category: Optional[str] = None,
        user_id: str = default_user_id,
    ) -> dict:
        items = notification_service.list_notifications(
            user_id, unread_only=unread_only, category=category
        )
        return {"items": items, "total": len(items)}

    @server.tool(description="Mark a notification as read.")
    def mark_notification_read(
        notification_id: str, user_id: str = default_user_id
    ) -> dict:
        return notification_service.mark_read(user_id, notification_id)

    @server.tool(description="Update notification channel preferences and quiet hours.")
    def update_notification_preferences(
        in_app_enabled: bool = True,
        desktop_enabled: bool = True,
        email_enabled: bool = False,
        whatsapp_enabled: bool = False,
        quiet_hours_enabled: bool = False,
        quiet_hours_start: str = "22:00",
        quiet_hours_end: str = "07:00",
        user_id: str = default_user_id,
    ) -> dict:
        return notification_service.update_preferences(
            user_id,
            NotificationPreferencesUpdate(
                in_app_enabled=in_app_enabled,
                desktop_enabled=desktop_enabled,
                email_enabled=email_enabled,
                whatsapp_enabled=whatsapp_enabled,
                quiet_hours_enabled=quiet_hours_enabled,
                quiet_hours_start=quiet_hours_start,
                quiet_hours_end=quiet_hours_end,
            ),
        )

    return server
