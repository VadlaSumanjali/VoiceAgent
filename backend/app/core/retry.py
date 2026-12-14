"""Retry helpers with exponential backoff and jitter for read-only external calls."""

import logging
import random
import time
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)
T = TypeVar("T")

_TRANSIENT_MARKERS = (
    "503",
    "unavailable",
    "service unavailable",
    "500",
    "internal error",
    "connection reset",
    "temporarily unavailable",
)


def is_transient_gemini_error(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return False
    msg = str(exc).lower()
    if "429" in msg or "resource_exhausted" in msg:
        return False
    if "401" in msg or "403" in msg or "api_key" in msg or "invalid" in msg:
        return False
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


def call_with_exponential_backoff(
    fn: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay_s: float = 0.4,
    operation_name: str = "external_call",
) -> T:
    """Retry read-only/idempotent calls on transient 5xx/connection failures with jitter."""
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt + 1 >= max_attempts or not is_transient_gemini_error(exc):
                raise
            delay = base_delay_s * (2**attempt) + random.uniform(0.05, 0.25)
            logger.warning(
                "%s transient failure (attempt %d/%d): %s; retrying in %.2fs",
                operation_name,
                attempt + 1,
                max_attempts,
                exc,
                delay,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc
