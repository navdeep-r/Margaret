"""Simple in-memory sliding-window rate limiter for API protection."""

from __future__ import annotations

import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Per-key in-memory rate limiter suitable for single-process prototype deployment."""

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, now: float | None = None) -> bool:
        """Return True if the request is within budget and record it."""
        ts = time.monotonic() if now is None else now
        bucket = self._events[key]
        cutoff = ts - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(ts)
        return True

    def retry_after_seconds(self, key: str, now: float | None = None) -> int:
        ts = time.monotonic() if now is None else now
        bucket = self._events.get(key)
        if not bucket:
            return 0
        wait = self.window_seconds - (ts - bucket[0])
        return max(1, int(round(wait)))
