"""Settings API routes."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user_id, get_services
from app.schemas.modules import SettingsUpdate
from app.services.container import ServiceContainer

router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("")
async def get_settings_endpoint(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.settings.get_settings(user_id)


@router.put("")
async def update_settings_endpoint(
    payload: SettingsUpdate,
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.settings.update_settings(user_id, payload)
