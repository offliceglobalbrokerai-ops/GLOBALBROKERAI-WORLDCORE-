"""Process-local sliding-window throttling for public authentication entry points."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock


class AuthRateLimiter:
    """Bounded per-key request window; use a shared gateway for multi-worker deployments."""

    def __init__(
        self, *, limit: int = 10, window_seconds: int = 60, max_keys: int = 10_000
    ) -> None:
        if limit < 1 or window_seconds < 1 or max_keys < 1:
            raise ValueError("Rate limit, window and max_keys must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        if not isinstance(key, str) or not key.strip():
            return False
        current = time.monotonic() if now is None else now
        with self._lock:
            events = self._events.get(key)
            if events is None:
                if len(self._events) >= self.max_keys:
                    cutoff = current - self.window_seconds
                    stale = [
                        name for name, items in self._events.items()
                        if not items or items[-1] <= cutoff
                    ]
                    for name in stale:
                        self._events.pop(name, None)
                    # Fail closed instead of growing memory without bound under
                    # high-cardinality or spoofed client identifiers.
                    if len(self._events) >= self.max_keys:
                        return False
                events = self._events[key]
            while events and events[0] <= current - self.window_seconds:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(current)
            return True
