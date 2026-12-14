"""Top-level API router."""

from fastapi import APIRouter

from app.api.routes.approvals import router as approvals_router
from app.api.routes.assistant import router as assistant_router
from app.api.routes.auth import router as auth_router
from app.api.routes.calendar import router as calendar_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.email import router as email_router
from app.api.routes.fitness import router as fitness_router
from app.api.routes.habits import router as habits_router
from app.api.routes.health import router as health_router
from app.api.routes.integrations import router as integrations_router
from app.api.routes.mcp import router as mcp_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.nutrition import router as nutrition_router
from app.api.routes.settings import router as settings_router
from app.api.routes.tasks import router as tasks_router
from app.api.routes.voice import router as voice_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(dashboard_router)
api_router.include_router(assistant_router)
api_router.include_router(tasks_router)
api_router.include_router(calendar_router)
api_router.include_router(habits_router)
api_router.include_router(fitness_router)
api_router.include_router(nutrition_router)
api_router.include_router(email_router)
api_router.include_router(notifications_router)
api_router.include_router(settings_router)
api_router.include_router(approvals_router)
api_router.include_router(mcp_router)
api_router.include_router(integrations_router)
api_router.include_router(voice_router)
