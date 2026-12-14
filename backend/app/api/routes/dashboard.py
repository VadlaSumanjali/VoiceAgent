"""Dashboard summary API route."""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user_id, get_services
from app.services.container import ServiceContainer

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    services: ServiceContainer = Depends(get_services),
    user_id: str = Depends(get_current_user_id),
) -> dict:
    return services.dashboard.get_summary(user_id)
