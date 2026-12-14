"""Notifications API routes."""

from typing import Optional
from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user_id, get_services
from app.schemas.modules import NotificationCreate, NotificationPreferencesUpdate
from app.services.container import ServiceContainer

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
async def list_notifications(
    unread_only: bool = Query(default=False),
    category: Optional[str] = Query(default=None),
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    items = services.notifications.list_notifications(
        user_id, unread_only=unread_only, category=category
    )
    return {
        "items": items,
        "total": len(items),
        "unread_count": sum(1 for n in items if not n["is_read"]),
        "channels": services.notifications.get_channel_status(),
    }


@router.post("", status_code=201)
async def create_notification(
    payload: NotificationCreate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.notifications.create_notification(user_id, payload)


@router.post("/{notification_id}/read")
async def mark_read(
    notification_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.notifications.mark_read(user_id, notification_id)


@router.post("/read-all")
async def mark_all_read(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    updated = services.notifications.mark_all_read(user_id)
    return {"updated": updated}


@router.post("/{notification_id}/retry")
async def retry_notification(
    notification_id: str,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.notifications.retry_notification(user_id, notification_id)


@router.get("/preferences")
async def get_preferences(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.notifications.get_preferences(user_id)


@router.put("/preferences")
async def update_preferences(
    payload: NotificationPreferencesUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.notifications.update_preferences(user_id, payload)
