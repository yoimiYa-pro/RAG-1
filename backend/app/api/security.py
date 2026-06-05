"""Optional Bearer auth and in-process rate limiting (IM20)."""

from __future__ import annotations

import asyncio
import time

from fastapi import Header
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import get_settings
from app.exceptions import RateLimitedError, UnauthorizedError
from app.schemas.errors import ErrorResponse

_EXEMPT_PATHS = frozenset({"/health", "/health/ready"})
_WINDOW_SECONDS = 60.0

_timestamps: list[float] = []
_rate_lock = asyncio.Lock()


def reset_rate_limit_state() -> None:
    """Clear sliding-window counters (for tests)."""
    _timestamps.clear()


def require_auth(authorization: str | None = Header(default=None)) -> None:
    """Validate Bearer token when ``auth_enabled``; no-op when disabled."""
    settings = get_settings()
    if not settings.auth_enabled:
        return
    expected = f"Bearer {settings.auth_token}"
    if authorization != expected:
        raise UnauthorizedError()


def _rate_limited_response() -> JSONResponse:
    exc = RateLimitedError()
    body = ErrorResponse(code=exc.code, message=exc.message, detail=exc.detail)
    return JSONResponse(status_code=exc.status_code, content=body.model_dump())


async def _check_rate_limit() -> JSONResponse | None:
    """Return 429 response when over limit; ``None`` when allowed or disabled."""
    limit = get_settings().rate_limit_per_minute
    if limit <= 0:
        return None
    now = time.monotonic()
    cutoff = now - _WINDOW_SECONDS
    async with _rate_lock:
        while _timestamps and _timestamps[0] <= cutoff:
            _timestamps.pop(0)
        if len(_timestamps) >= limit:
            return _rate_limited_response()
        _timestamps.append(now)
    return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Process-wide sliding-window rate limiter; ``rate_limit_per_minute=0`` disables."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if request.url.path not in _EXEMPT_PATHS:
            blocked = await _check_rate_limit()
            if blocked is not None:
                return blocked
        return await call_next(request)


def is_exempt_path(path: str) -> bool:
    """Return whether ``path`` skips rate limiting (health probes)."""
    return path in _EXEMPT_PATHS


def sliding_window_count(*, now: float | None = None) -> int:
    """Return current in-window request count (testing helper)."""
    current = time.monotonic() if now is None else now
    cutoff = current - _WINDOW_SECONDS
    return sum(1 for ts in _timestamps if ts > cutoff)
