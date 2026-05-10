from __future__ import annotations

import time
from collections import defaultdict, deque


class TokenBucketPerMinute:
    """In-memory per-key sliding window rate limiter.

    Designed for the AI-vision per-server limiter. Survives within process
    only — restart resets all counters, which is fine for a 1-minute window.
    """

    def __init__(self, *, max_per_minute: int) -> None:
        self.max = max_per_minute
        self._hits: dict[int, deque[float]] = defaultdict(deque)

    def try_acquire(self, key: int, *, now: float | None = None) -> bool:
        ts = now if now is not None else time.monotonic()
        cutoff = ts - 60.0
        dq = self._hits[key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= self.max:
            return False
        dq.append(ts)
        return True

    def current(self, key: int, *, now: float | None = None) -> int:
        ts = now if now is not None else time.monotonic()
        cutoff = ts - 60.0
        dq = self._hits.get(key)
        if dq is None:
            return 0
        while dq and dq[0] < cutoff:
            dq.popleft()
        return len(dq)
