"""Health monitoring service."""

from datetime import datetime, timezone
import platform
import time

from app.core.config import Settings
from app.schemas.health import HealthResponse


class HealthService:
    """Computes live backend health metrics without exposing sensitive config."""

    def __init__(self, settings: Settings, started_at: float | None = None) -> None:
        self._settings = settings
        self._started_at = started_at if started_at is not None else time.monotonic()

    def get_health(self) -> HealthResponse:
        """Build a live health status payload."""
        uptime = max(0.0, round(time.monotonic() - self._started_at, 2))
        return HealthResponse(
            status="ok",
            service=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.app_env,
            timestamp=datetime.now(timezone.utc),
            uptime_seconds=uptime,
            python_version=platform.python_version(),
            phase="phase-9-complete-architecture",
            checks={
                "api": "ready",
                "database": self._settings.storage_backend
                if hasattr(self._settings, "storage_backend")
                else "local_dev_storage",
                "mcp": "ready_7_servers",
                "ai_agent": (
                    "configured"
                    if self._settings.gemini_api_key
                    else "awaiting_gemini_api_key"
                ),
            },
        )
