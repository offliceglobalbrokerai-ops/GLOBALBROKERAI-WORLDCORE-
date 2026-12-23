"""Synchronous in-process event bus with safe subscription management."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import RLock
from uuid import uuid4


@dataclass(frozen=True)
class Event:
    name: str
    payload: dict[str, object] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("event name must be a non-empty string")


EventHandler = Callable[[Event], None]


class EventBus:
    """Dispatches to every handler in a stable snapshot, then re-raises the first error."""

    def __init__(self) -> None:
        self._handlers: dict[str, dict[str, EventHandler]] = {}
        self._lock = RLock()

    def subscribe(self, event_name: str, handler: EventHandler) -> Callable[[], bool]:
        if not isinstance(event_name, str) or not event_name.strip():
            raise ValueError("event_name must be non-empty")
        if not callable(handler):
            raise TypeError("handler must be callable")
        token = str(uuid4())
        with self._lock:
            self._handlers.setdefault(event_name, {})[token] = handler

        def unsubscribe() -> bool:
            with self._lock:
                subscribers = self._handlers.get(event_name)
                if subscribers is None or token not in subscribers:
                    return False
                del subscribers[token]
                if not subscribers:
                    self._handlers.pop(event_name, None)
                return True

        return unsubscribe

    def publish(self, event: Event) -> int:
        with self._lock:
            handlers = tuple(self._handlers.get(event.name, {}).values())
        first_error: Exception | None = None
        for handler in handlers:
            try:
                handler(event)
            except Exception as exc:
                if first_error is None:
                    first_error = exc
        if first_error is not None:
            raise first_error
        return len(handlers)

    def subscriber_count(self, event_name: str | None = None) -> int:
        with self._lock:
            if event_name is not None:
                return len(self._handlers.get(event_name, {}))
            return sum(len(handlers) for handlers in self._handlers.values())
