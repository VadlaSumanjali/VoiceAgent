"""External integrations status and OAuth API routes."""

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_current_user_id, get_services
from app.services.container import ServiceContainer

router = APIRouter(prefix="/integrations", tags=["Integrations"])


@router.get("")
async def list_integrations(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    google = services.google_oauth.get_status(user_id)
    whatsapp_configured = services.whatsapp_provider.configured
    return {
        "integrations": [
            {
                **google,
                "display_name": "Google (Gmail & Calendar)",
            },
            {
                "provider": "whatsapp",
                "display_name": "WhatsApp Business Platform",
                "credentials_configured": bool(
                    services.settings._app_settings.whatsapp_access_token
                    and services.settings._app_settings.whatsapp_phone_number_id
                ),
                "connected": whatsapp_configured,
                "required_scopes": ["whatsapp_business_messaging"],
            },
            {
                "provider": "desktop_notifications",
                "display_name": "Windows Desktop Notifications",
                "credentials_configured": True,
                "connected": True,
                "required_scopes": [],
            },
        ]
    }


@router.get("/google/auth-url")
async def get_google_auth_url(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return {"auth_url": services.google_oauth.build_auth_url(user_id)}


@router.get("/google/callback")
async def google_oauth_callback(
    code: str = Query(...),
    state: str = Query(...),
    services: ServiceContainer = Depends(get_services),
) -> dict:
    return services.google_oauth.exchange_code(code, state)


@router.post("/google/disconnect")
async def disconnect_google(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.google_oauth.disconnect(user_id)
