"""In-process rate limiting. SEC-011a..SEC-011f, ADR-021.

ADR-021: an in-process fixed-window counter behind a `RateLimiter` Protocol — no Redis, no
persistence. Correct only for a single API replica (`DOP-007` is load-bearing for this too);
counters reset on process restart, which is an accepted consequence, not a bug.

Keying and limits are applied per-route via FastAPI dependencies (`rate_limited_by_ip`/
`rate_limited_by_user`), not one blanket ASGI middleware — the public auth route has no
resolved user yet, and different route groups need different limits (SEC-011a..d).
"""

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from fastapi import Request

from app.auth.dependencies import CurrentUser
from app.config import settings
from app.errors import RateLimitError


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    retry_after_seconds: int


class RateLimiter(Protocol):
    async def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitResult: ...


class InProcessFixedWindowRateLimiter:
    """A fixed-window counter per key. Not thread-safe across processes (ADR-021 doesn't need
    it to be); `asyncio.Lock` only serialises concurrent requests within this one process."""

    def __init__(self) -> None:
        self._counters: dict[str, tuple[int, int]] = {}  # key -> (window_start_epoch, count)

    async def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
        now = int(time.time())
        window_start, count = self._counters.get(key, (now, 0))
        if now - window_start >= window_seconds:
            window_start, count = now, 0
        count += 1
        self._counters[key] = (window_start, count)
        if count > limit:
            retry_after = max(1, window_seconds - (now - window_start))
            return RateLimitResult(allowed=False, retry_after_seconds=retry_after)
        return RateLimitResult(allowed=True, retry_after_seconds=0)

    def reset(self) -> None:
        """Test-only: clears all counters (backend/tests/conftest.py's autouse fixture)."""
        self._counters.clear()


_limiter = InProcessFixedWindowRateLimiter()


def get_rate_limiter() -> InProcessFixedWindowRateLimiter:
    """Module-level singleton, mirroring `app.providers.factory`'s `lru_cache`d client
    pattern — one instance per process, shared by every route dependency."""
    return _limiter


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limited_by_ip(
    *, limit_attr: str, window_seconds: int
) -> Callable[..., Awaitable[None]]:
    """For the public, unauthenticated auth route (SEC-011a) — keyed by client IP."""

    async def dependency(request: Request) -> None:
        limit = getattr(settings, limit_attr)
        result = await _limiter.check(
            f"ip:{_client_ip(request)}:{limit_attr}", limit=limit, window_seconds=window_seconds
        )
        if not result.allowed:
            # SEC-046: the body/headers carry only Retry-After, never remaining quota or any
            # other user's consumption.
            raise RateLimitError(
                "Too many requests.", retry_after_seconds=result.retry_after_seconds
            )

    return dependency


def rate_limited_by_user(
    *, limit_attr: str, window_seconds: int
) -> Callable[..., Awaitable[None]]:
    """For authenticated routes (SEC-011b..d) — keyed by user id. `CurrentUser` re-requests
    `get_current_user`, which FastAPI caches per-request, so this never re-runs the JWT/DB
    lookup already done by the router-level dependency."""

    async def dependency(user: CurrentUser) -> None:
        limit = getattr(settings, limit_attr)
        result = await _limiter.check(
            f"user:{user.id}:{limit_attr}", limit=limit, window_seconds=window_seconds
        )
        if not result.allowed:
            raise RateLimitError(
                "Too many requests.", retry_after_seconds=result.retry_after_seconds
            )

    return dependency
