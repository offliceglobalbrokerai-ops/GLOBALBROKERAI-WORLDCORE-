"""Small synchronous in-process event bus."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from typing import Callable
from uuid import uuid4


@dataclass(frozen=True)
class Event:
    name: str
    payload: dict[str, object] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


EventHandler = Callable[[Event], None]


class EventBus:
    """Dispatches events to local subscribers; handlers run synchronously."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[EventHandler]] = {}
        self._lock = RLock()

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        if not event_name.strip():
            raise ValueError("event_name must be non-empty")
        with self._lock:
            self._handlers.setdefault(event_name, []).append(handler)

    def publish(self, event: Event) -> int:
        with self._lock:
            handlers = tuple(self._handlers.get(event.name, ()))
        for handler in handlers:
            handler(event)
        return len(handlers)
