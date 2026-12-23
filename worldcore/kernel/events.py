"""Synchronous in-process event bus with safe subscription management."""

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
import json
import re
from threading import RLock
from uuid import uuid4

_EVENT_NAME = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_MAX_EVENT_BYTES = 65536
_FORBIDDEN_PAYLOAD_KEYS = (
    "password", "passwd", "secret", "token", "credential",
    "private_key", "api_key", "apikey", "authorization",
)


@dataclass(frozen=True)
class Event:
    name: str
    payload: dict[str, object] = field(default_factory=dict)
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if (
            not isinstance(self.name, str)
            or len(self.name) > 160
            or not _EVENT_NAME.fullmatch(self.name)
        ):
            raise ValueError("event name must be a valid lowercase identifier (max 160 characters)")
        if (
            not isinstance(self.event_id, str)
            or not self.event_id
            or len(self.event_id) > 128
            or not self.event_id.isprintable()
        ):
            raise ValueError("event_id must be printable text of 1 to 128 characters")
        if not isinstance(self.occurred_at, datetime) or self.occurred_at.tzinfo is None:
            raise ValueError("occurred_at must be a timezone-aware datetime")
        if not isinstance(self.payload, dict):
            raise ValueError("event payload must be a JSON object")
        payload = deepcopy(self.payload)

        def reject_secret_fields(value: object) -> None:
            if isinstance(value, dict):
                for key, child in value.items():
                    normalized = str(key).lower()
                    if any(part in normalized for part in _FORBIDDEN_PAYLOAD_KEYS):
                        raise ValueError("secret or credential fields are not allowed in kernel events")
                    reject_secret_fields(child)
            elif isinstance(value, list):
                for child in value:
                    reject_secret_fields(child)

        reject_secret_fields(payload)
        try:
            encoded = json.dumps(
                payload, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("event payload must contain finite JSON data only") from exc
        if len(encoded.encode("utf-8")) > _MAX_EVENT_BYTES:
            raise ValueError("event payload exceeds 64 KiB")
        object.__setattr__(self, "payload", payload)


EventHandler = Callable[[Event], None]


class EventBus:
    """Dispatches to a stable subscriber snapshot; handler exceptions propagate."""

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
        # A subscriber must not mutate the payload observed by another subscriber.
        for handler in handlers:
            handler(deepcopy(event))
        return len(handlers)

    def publish_resilient(self, event: Event) -> list[dict[str, str]]:
        """Dispatch to every subscriber and return isolated handler failures."""
        with self._lock:
            handlers = tuple(self._handlers.get(event.name, {}).values())
        failures: list[dict[str, str]] = []
        for handler in handlers:
            try:
                handler(deepcopy(event))
            except Exception as exc:
                failures.append({"error": type(exc).__name__})
        return failures

    def subscriber_count(self, event_name: str | None = None) -> int:
        with self._lock:
            if event_name is not None:
                return len(self._handlers.get(event_name, {}))
            return sum(len(handlers) for handlers in self._handlers.values())
