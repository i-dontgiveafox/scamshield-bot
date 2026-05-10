from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import NamedTuple


class _Hit(NamedTuple):
    channel_id: int
    timestamp: float


class RollingWindow:
    """Per-(guild,user) rolling window of channel hits.

    Used to detect coordinated cross-channel spam: same user posting in
    N distinct channels inside `window_seconds` is a strong signal of a
    compromised account spraying scam content.

    All operations are O(k) in the number of hits per user inside the
    window, which is bounded in practice by Discord rate limits.
    Not thread-safe — designed for the single-threaded asyncio event loop.
    """

    def __init__(self, window_seconds: float = 30.0) -> None:
        self.window_seconds = window_seconds
        self._hits: dict[tuple[int, int], deque[_Hit]] = defaultdict(deque)

    def record(
        self,
        guild_id: int,
        user_id: int,
        channel_id: int,
        timestamp: float | None = None,
    ) -> int:
        ts = timestamp if timestamp is not None else time.monotonic()
        key = (guild_id, user_id)
        dq = self._hits[key]
        dq.append(_Hit(channel_id, ts))
        self._evict(dq, ts)
        return self._distinct_count(dq)

    def distinct_channels(
        self,
        guild_id: int,
        user_id: int,
        now: float | None = None,
    ) -> int:
        ts = now if now is not None else time.monotonic()
        key = (guild_id, user_id)
        dq = self._hits.get(key)
        if dq is None:
            return 0
        self._evict(dq, ts)
        return self._distinct_count(dq)

    def channel_ids(
        self,
        guild_id: int,
        user_id: int,
        now: float | None = None,
    ) -> set[int]:
        ts = now if now is not None else time.monotonic()
        key = (guild_id, user_id)
        dq = self._hits.get(key)
        if dq is None:
            return set()
        self._evict(dq, ts)
        return {h.channel_id for h in dq}

    def reset_user(self, guild_id: int, user_id: int) -> None:
        self._hits.pop((guild_id, user_id), None)

    def cleanup(self, now: float | None = None) -> int:
        ts = now if now is not None else time.monotonic()
        empty: list[tuple[int, int]] = []
        for key, dq in self._hits.items():
            self._evict(dq, ts)
            if not dq:
                empty.append(key)
        for k in empty:
            del self._hits[k]
        return len(empty)

    def _evict(self, dq: deque[_Hit], now: float) -> None:
        cutoff = now - self.window_seconds
        while dq and dq[0].timestamp < cutoff:
            dq.popleft()

    @staticmethod
    def _distinct_count(dq: deque[_Hit]) -> int:
        return len({h.channel_id for h in dq})
