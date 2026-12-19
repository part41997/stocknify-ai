"""Request rate limiting with optional Redis and an in-memory fallback."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        import redis

        self._client = redis.Redis.from_url(url, decode_responses=True)

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        pipe = self._client.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        count, _ = pipe.execute()
        return int(count) <= limit


_memory = MemoryRateLimiter()
_redis: RedisRateLimiter | None = None


def _limiter():
    global _redis
    settings = get_settings()
    if settings.redis_url:
        if _redis is None:
            try:
                _redis = RedisRateLimiter(settings.redis_url)
            except Exception as exc:  # noqa: BLE001
                logger.warning("redis_rate_limit_unavailable", error=str(exc))
                return _memory
        try:
            _redis._client.ping()
            return _redis
        except Exception as exc:  # noqa: BLE001
            logger.warning("redis_rate_limit_unavailable", error=str(exc))
            return _memory
    return _memory


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        if not settings.rate_limit_enabled or request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path
        ip = client_ip(request)
        limiter = _limiter()
        if path.endswith("/auth/login"):
            allowed = limiter.allow(f"login:{ip}", settings.rate_limit_login_per_minute, 60)
        elif path.endswith("/health"):
            allowed = True
        else:
            allowed = limiter.allow(f"api:{ip}", settings.rate_limit_per_minute, 60)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests. Wait a minute and try again.",
                        "details": {},
                    }
                },
            )
        return await call_next(request)
