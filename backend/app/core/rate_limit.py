import time
from collections import defaultdict
from threading import Lock
from fastapi import Request, status
from fastapi.responses import JSONResponse

from app.core.config import settings

_RATE_LIMITS = {
    "/api/v1/auth/login": {"max": 5, "window": 60},
    "/api/v1/auth/register": {"max": 10, "window": 60},
    "/api/v1/auth/refresh": {"max": 20, "window": 60},
    "/api/v1/auth/forgot-password": {"max": 5, "window": 60},
    "/api/v1/auth/reset-password": {"max": 10, "window": 60},
    "/api/v1/auth/verify-email": {"max": 10, "window": 60},
    "/api/v1/auth/verify-phone": {"max": 10, "window": 60},
    "/api/v1/auth/me/phone": {"max": 5, "window": 60},
    "default": {"max": 100, "window": 60},
}


class RateLimiter:
    def __init__(self):
        self._store = defaultdict(list)
        self._lock = Lock()

    def is_allowed(self, key: str, max_requests: int, window_seconds: int) -> bool:
        now = time.time()
        with self._lock:
            timestamps = self._store[key]
            cutoff = now - window_seconds
            self._store[key] = [t for t in timestamps if t > cutoff]
            if len(self._store[key]) >= max_requests:
                return False
            self._store[key].append(now)
            return True


rate_limiter = RateLimiter()


def rate_limit_for_path(path: str) -> dict:
    for route_pattern, limits in _RATE_LIMITS.items():
        if route_pattern != "default" and path.startswith(route_pattern):
            return limits
    return _RATE_LIMITS["default"]


def client_key(request: Request) -> str:
    if settings.TRUSTED_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    client = request.client
    return client.host if client else "unknown"


async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    limits = rate_limit_for_path(path)
    key = f"{client_key(request)}:{path}"
    if not rate_limiter.is_allowed(key, limits["max"], limits["window"]):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Too many requests. Please try again later."},
        )
    return await call_next(request)
