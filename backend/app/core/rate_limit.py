"""Simple thread-safe in-memory sliding-window rate limiter (single-process only)."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request, status

from app.config import settings

_MAX_TRACKED_KEYS = 4096


class InMemoryRateLimiter:
    """Sliding-window rate limiter keyed by (bucket, client_ip)."""

    def __init__(self) -> None:
        self._hits: Dict[Tuple[str, str], Deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Clear all recorded hits (useful for test isolation)."""
        with self._lock:
            self._hits.clear()

    def check(self, bucket: str, client_ip: str, limit: int, window_seconds: int) -> int:
        """Record a request or raise HTTP 429; returns Retry-After seconds on denial."""
        if limit <= 0 or window_seconds <= 0:
            return 0

        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)

        with self._lock:
            # Opportunistic cleanup so memory stays bounded across many distinct IPs.
            if len(self._hits) > _MAX_TRACKED_KEYS:
                stale_keys = [
                    k for k, dq in self._hits.items() if not dq or dq[-1] <= cutoff
                ]
                for sk in stale_keys:
                    self._hits.pop(sk, None)

            dq = self._hits.get(key)
            if dq is None:
                dq = deque()
                self._hits[key] = dq

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                retry_after = max(1, int(math.ceil(window_seconds - (now - dq[0]))))
                return retry_after

            dq.append(now)
            return 0


rate_limiter = InMemoryRateLimiter()


def get_client_ip(request: Request) -> str:
    """Return peer socket IP (does not trust spoofable X-Forwarded-For headers)."""
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit_attr: str):
    """FastAPI dependency enforcing an in-memory per-IP rate limit configured on settings."""

    async def _dependency(request: Request) -> None:
        if not settings.RATE_LIMIT_ENABLED:
            return
        limit = int(getattr(settings, limit_attr))
        window = int(settings.RATE_LIMIT_WINDOW_SECONDS)
        retry_after = rate_limiter.check(bucket, get_client_ip(request), limit, window)
        if retry_after > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {bucket}. Try again in {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    return _dependency
