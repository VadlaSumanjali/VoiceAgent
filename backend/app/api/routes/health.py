"""Health endpoint routes."""

from fastapi import APIRouter, Request

from app.schemas.health import HealthResponse
from app.services.health_service import HealthService

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check backend service health",
)
async def get_health(request: Request) -> HealthResponse:
    """Return real-time backend status, version, uptime, and component states."""
    health_service: HealthService = request.app.state.health_service
    return health_service.get_health()
