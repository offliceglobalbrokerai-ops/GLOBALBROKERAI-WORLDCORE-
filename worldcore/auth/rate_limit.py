"""Process-local sliding-window throttling for public authentication entry points."""
from __future__ import annotations
import time
from collections import defaultdict,deque
from threading import Lock

class AuthRateLimiter:
    """Bounded per-key request window; use a shared gateway for multi-worker deployments."""
    def __init__(self,*,limit: int=10,window_seconds: int=60) -> None:
        if limit<1 or window_seconds<1: raise ValueError("Rate limit and window must be positive")
        self.limit,self.window_seconds=limit,window_seconds
        self._events: dict[str,deque[float]]=defaultdict(deque)
        self._lock=Lock()
    def allow(self,key: str,*,now: float|None=None) -> bool:
        current=time.monotonic() if now is None else now
        with self._lock:
            events=self._events[key]
            while events and events[0]<=current-self.window_seconds: events.popleft()
            if len(events)>=self.limit: return False
            events.append(current)
            if len(self._events)>10_000:
                stale=[name for name,items in self._events.items() if not items or items[-1]<=current-self.window_seconds]
                for name in stale: self._events.pop(name,None)
            return True
