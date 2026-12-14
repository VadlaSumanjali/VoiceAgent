"""Supabase authentication API routes (signup, login, refresh, logout, current user)."""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_services
from app.core.auth import (
    AuthenticatedUser,
    SupabaseAuthClient,
    bind_request_auth_context,
    reset_request_auth_context,
)
from app.services.container import ServiceContainer

router = APIRouter(prefix="/auth", tags=["Authentication"])


class AuthSignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=256)
    display_name: str = Field(default="", max_length=120)


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=256)


class AuthRefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10, max_length=4096)


@router.get("/status")
async def get_auth_status(request: Request) -> dict:
    """Public auth capability metadata (never exposes secrets or keys)."""
    settings = request.app.state.settings
    return {
        "auth_required": bool(settings.supabase_auth_required),
        "storage_backend": settings.storage_backend,
        "supabase_configured": bool(
            settings.supabase_url.strip() and settings.supabase_anon_key.strip()
        ),
    }


@router.post("/signup", status_code=201)
async def signup(
    payload: AuthSignupRequest,
    request: Request,
    services: ServiceContainer = Depends(get_services),
) -> dict:
    client = SupabaseAuthClient(request.app.state.settings)
    session = client.signup(
        email=payload.email.strip(),
        password=payload.password,
        display_name=payload.display_name.strip(),
    )
    user = session.get("user")
    if user and user.get("id") and session.get("access_token"):
        if hasattr(services, "audit") and services.audit is not None:
            tok = bind_request_auth_context(user["id"], session["access_token"])
            try:
                services.audit.record(
                    user["id"], action="auth.signup", resource_type="profile", resource_id=user["id"]
                )
            finally:
                reset_request_auth_context(tok)
    return session


@router.post("/login")
async def login(
    payload: AuthLoginRequest,
    request: Request,
    services: ServiceContainer = Depends(get_services),
) -> dict:
    client = SupabaseAuthClient(request.app.state.settings)
    session = client.login(email=payload.email.strip(), password=payload.password)
    user = session.get("user")
    if user and user.get("id") and session.get("access_token") and hasattr(services, "audit") and services.audit is not None:
        tok = bind_request_auth_context(user["id"], session["access_token"])
        try:
            services.audit.record(
                user["id"], action="auth.login", resource_type="session", resource_id=user["id"]
            )
        finally:
            reset_request_auth_context(tok)
    return session


@router.post("/refresh")
async def refresh(payload: AuthRefreshRequest, request: Request) -> dict:
    client = SupabaseAuthClient(request.app.state.settings)
    return client.refresh(refresh_token=payload.refresh_token)


@router.post("/logout")
async def logout(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
) -> dict:
    settings = request.app.state.settings
    if hasattr(services, "audit") and services.audit is not None:
        services.audit.record(
            user.user_id, action="auth.logout", resource_type="session", resource_id=user.user_id
        )
    if user.access_token and settings.supabase_url.strip() and settings.supabase_anon_key.strip():
        client = SupabaseAuthClient(settings)
        return client.logout(access_token=user.access_token)
    return {"logged_out": True}


@router.get("/me")
async def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    services: ServiceContainer = Depends(get_services),
) -> dict:
    profile = None
    if hasattr(services, "profiles") and services.profiles is not None:
        try:
            profile = services.profiles.get_profile(user.user_id)
        except Exception:
            profile = None
    return {
        "user_id": user.user_id,
        "email": user.email,
        "role": user.role,
        "expires_at": user.expires_at,
        "profile": profile,
    }
