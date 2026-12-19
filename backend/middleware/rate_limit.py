"""Sliding-window in-memory rate limiter matching Aawaz endpoint limits."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Callable

from fastapi import Request

from backend.lib.errors import too_many


class SlidingWindowLimiter:
    def __init__(self, *, window_seconds: int, limit: int, message: str, key_prefix: str, per_user: bool = False) -> None:
        self.window_seconds = window_seconds
        self.limit = limit
        self.message = message
        self.key_prefix = key_prefix
        self.per_user = per_user
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _key(self, request: Request) -> str:
        user = getattr(request.state, "user", None)
        if self.per_user and user:
            return f"{self.key_prefix}:u:{user['id']}"
        client_host = request.client.host if request.client else "unknown"
        return f"{self.key_prefix}:ip:{client_host}"

    def check(self, request: Request) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        key = self._key(request)
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.limit:
                raise too_many("rate_limited", self.message)
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


api_limiter = SlidingWindowLimiter(
    window_seconds=5 * 60,
    limit=1000,
    key_prefix="api",
    message="Too many requests. Please slow down and try again shortly.",
)
auth_limiter = SlidingWindowLimiter(
    window_seconds=15 * 60,
    limit=60,
    key_prefix="auth",
    message="Too many sign-in attempts. Please try again later.",
)
report_create_limiter = SlidingWindowLimiter(
    window_seconds=60 * 60,
    limit=20,
    key_prefix="report",
    per_user=True,
    message="You have submitted many reports in the last hour. Please try again later.",
)
verification_limiter = SlidingWindowLimiter(
    window_seconds=60 * 60,
    limit=30,
    key_prefix="verify",
    per_user=True,
    message="Too many verification actions. Please try again later.",
)
speech_limiter = SlidingWindowLimiter(
    window_seconds=60 * 60,
    limit=20,
    key_prefix="speech",
    per_user=True,
    message="Too many voice recordings in a short time. Please try again later.",
)
translate_limiter = SlidingWindowLimiter(
    window_seconds=60 * 60,
    limit=60,
    key_prefix="translate",
    per_user=True,
    message="Too many translation requests. Please try again later.",
)


def limit_with(limiter: SlidingWindowLimiter) -> Callable[[Request], None]:
    def _dep(request: Request) -> None:
        limiter.check(request)

    return _dep
