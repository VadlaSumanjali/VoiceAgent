"""Shared FastAPI route dependencies (async so ContextVars remain bound to the request task)."""

from typing import Optional
from fastapi import Request

from app.core.auth import (
    AuthenticatedUser,
    resolve_authenticated_user,
    resolve_optional_authenticated_user,
)
from app.services.container import ServiceContainer


async def get_services(request: Request) -> ServiceContainer:
    return request.app.state.services


async def get_current_user(request: Request) -> AuthenticatedUser:
    return resolve_authenticated_user(request, request.app.state.settings)


async def get_current_user_id(request: Request) -> str:
    user = await get_current_user(request)
    return user.user_id


async def optional_current_user(request: Request) -> Optional[AuthenticatedUser]:
    return resolve_optional_authenticated_user(request, request.app.state.settings)
