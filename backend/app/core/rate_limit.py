"""Simple thread-safe in-memory sliding-window rate limiter (single-process only)."""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque
from typing import Deque, Tuple

from fastapi import HTTPException, Request, status

from app.config import settings

_MAX_TRACKED_KEYS = 4096


class InMemoryRateLimiter:
    """Sliding-window rate limiter keyed by (bucket, client_ip) with bounded LRU eviction."""

    def __init__(self, max_tracked_keys: int = _MAX_TRACKED_KEYS) -> None:
        self._max_tracked_keys = max(1, int(max_tracked_keys))
        self._hits: "OrderedDict[Tuple[str, str], Deque[float]]" = OrderedDict()
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Clear all recorded hits (useful for test isolation)."""
        with self._lock:
            self._hits.clear()

    def check(self, bucket: str, client_ip: str, limit: int, window_seconds: int) -> int:
        """Record a request or return Retry-After seconds on denial."""
        if limit <= 0 or window_seconds <= 0:
            return 0

        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)

        with self._lock:
            dq = self._hits.get(key)
            if dq is None:
                # Purge expired entries first, then enforce hard LRU cap even under active floods.
                if len(self._hits) >= self._max_tracked_keys:
                    stale_keys = [
                        k for k, existing_dq in self._hits.items()
                        if not existing_dq or existing_dq[-1] <= cutoff
                    ]
                    for sk in stale_keys:
                        self._hits.pop(sk, None)
                    while len(self._hits) >= self._max_tracked_keys:
                        self._hits.popitem(last=False)
                dq = deque()
                self._hits[key] = dq
            else:
                self._hits.move_to_end(key)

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
