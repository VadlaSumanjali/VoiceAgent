"""Sanitized audit logging service (never records passwords, tokens, or API keys)."""

import logging
from typing import Any, Dict, List, Optional

from app.repositories.interfaces import AuditLogRepository

logger = logging.getLogger(__name__)

_REDACTED_KEYS = {
    "password",
    "passcode",
    "access_token",
    "refresh_token",
    "token",
    "api_key",
    "secret",
    "client_secret",
    "authorization",
    "cookie",
    "service_role_key",
    "supabase_service_role_key",
    "gemini_api_key",
}


def sanitize_audit_metadata(value: Any) -> Any:
    """Recursively scrub secrets/credentials before persisting audit metadata."""
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if key_lower in _REDACTED_KEYS or any(
                frag in key_lower for frag in ("token", "secret", "password", "api_key")
            ):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = sanitize_audit_metadata(v)
        return sanitized
    if isinstance(value, list):
        return [sanitize_audit_metadata(item) for item in value]
    return value


class AuditService:
    """Records security and resource actions to the user's AuditLogRepository."""

    def __init__(self, repo: Optional[AuditLogRepository]) -> None:
        self._repo = repo

    def record(
        self,
        user_id: str,
        *,
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[dict]:
        if self._repo is None:
            return None
        try:
            clean_meta = sanitize_audit_metadata(metadata or {})
            return self._repo.append_log(
                user_id,
                action,
                resource_type,
                resource_id=resource_id,
                metadata=clean_meta,
            )
        except Exception as exc:
            logger.warning("Audit log write skipped (%s): %s", action, exc)
            return None

    def list_logs(self, user_id: str, limit: int = 50) -> List[dict]:
        if self._repo is None:
            return []
        return self._repo.list_logs(user_id, limit=limit)
