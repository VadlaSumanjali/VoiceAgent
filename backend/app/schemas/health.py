"""Health check response schema."""

from datetime import datetime
from typing import Dict
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Structured health check response."""

    status: str = Field(..., description="Overall service health status (ok/degraded)")
    service: str = Field(..., description="Service display name")
    version: str = Field(..., description="Application version")
    environment: str = Field(..., description="Runtime environment")
    timestamp: datetime = Field(..., description="Current UTC timestamp")
    uptime_seconds: float = Field(..., ge=0, description="Backend process uptime in seconds")
    python_version: str = Field(..., description="Python runtime version")
    phase: str = Field(..., description="Current active build phase")
    checks: Dict[str, str] = Field(
        default_factory=dict,
        description="Component readiness checks",
    )
