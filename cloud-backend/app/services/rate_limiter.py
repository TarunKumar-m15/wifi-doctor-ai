from __future__ import annotations

import threading
import time
from collections import deque


class SlidingWindowRateLimiter:
    """Thread-safe, bounded-memory per-IP sliding-window rate limiter."""

    def __init__(self, *, max_tracked_keys: int = 10_000) -> None:
        self._max_tracked_keys = max_tracked_keys
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check(
        self,
        *,
        client_ip: str,
        bucket: str,
        limit: int,
        window_seconds: float = 60.0,
    ) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (client_ip or "unknown", bucket)

        with self._lock:
            if key not in self._buckets and len(self._buckets) >= self._max_tracked_keys:
                # Evict oldest inserted key to keep memory strictly bounded.
                oldest_key = next(iter(self._buckets))
                del self._buckets[oldest_key]

            timestamps = self._buckets.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                retry_after = max(1, int(window_seconds - (now - timestamps[0])) + 1)
                return False, retry_after

            timestamps.append(now)
            return True, 0
