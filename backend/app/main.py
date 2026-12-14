"""FastAPI application entry point."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
import math
from pathlib import Path
import time
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.auth import (
    bind_request_auth_context,
    reset_request_auth_context,
    resolve_optional_authenticated_user,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import _error_payload, register_exception_handlers
from app.core.logging import configure_logging
from app.repositories.container import RepositoryContainer, create_repositories
from app.services.container import create_services

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown lifecycle."""
    settings: Settings = app.state.settings
    logger.info(
        "Starting %s v%s (%s) on %s:%s",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        settings.api_host,
        settings.api_port,
    )
    yield
    logger.info("Shutting down %s backend cleanly.", settings.app_name)


def create_app(
    settings: Settings | None = None,
    *,
    repos: Optional[RepositoryContainer] = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    resolved_settings.validate_runtime_configuration()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="FastAPI backend for the Voxa desktop assistant.",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    started_at = time.monotonic()
    if resolved_settings.local_storage_path.strip():
        default_store_path: Optional[Path] = Path(resolved_settings.local_storage_path)
    elif resolved_settings.app_env == "test":
        default_store_path = None
    else:
        default_store_path = (
            Path(__file__).resolve().parent.parent / "data" / "dev_store.json"
        )
    resolved_repos = repos or create_repositories(
        resolved_settings, local_storage_path=default_store_path
    )
    services = create_services(
        repos=resolved_repos,
        app_settings=resolved_settings,
        started_at=started_at,
    )

    app.state.settings = resolved_settings
    app.state.started_at = started_at
    app.state.repos = resolved_repos
    app.state.services = services
    app.state.health_service = services.health

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    register_exception_handlers(app)

    rate_buckets: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def request_context_and_rate_limit(request: Request, call_next):
        ctx_tokens = bind_request_auth_context(None, None)
        try:
            path = request.url.path
            is_ai_route = (
                path.startswith("/api/voice/")
                or path == "/api/assistant/chat"
                or path.startswith("/api/mcp/")
            )
            is_auth_route = path in (
                "/api/auth/login",
                "/api/auth/signup",
                "/api/auth/refresh",
            )

            should_enforce = resolved_settings.rate_limit_enabled and (
                is_ai_route or is_auth_route
            )
            if should_enforce and (
                resolved_settings.app_env != "test"
                or getattr(app.state, "force_rate_limit_in_tests", False)
            ):
                client_host = request.client.host if request.client else "unknown"
                limit_rpm = (
                    resolved_settings.rate_limit_auth_rpm
                    if is_auth_route
                    else resolved_settings.rate_limit_ai_rpm
                )
                subject_key = f"ip:{client_host}"
                if is_ai_route:
                    try:
                        verified = resolve_optional_authenticated_user(
                            request, resolved_settings
                        )
                    except HTTPException:
                        verified = None
                    if verified is not None:
                        subject_key = f"user:{verified.user_id}"

                now = time.monotonic()
                bucket_key = f"{subject_key}:{path}"
                bucket = rate_buckets[bucket_key]
                while bucket and (now - bucket[0]) >= 60.0:
                    bucket.popleft()
                if len(bucket) >= limit_rpm:
                    retry_after = max(1, math.ceil(60.0 - (now - bucket[0])))
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": str(retry_after)},
                        content=_error_payload(
                            code="RATE_LIMIT_EXCEEDED",
                            message="Too many requests. Please wait before retrying.",
                        ),
                    )
                bucket.append(now)

            return await call_next(request)
        finally:
            reset_request_auth_context(ctx_tokens)

    app.include_router(api_router)

    return app


app = create_app()
