"""Deterministic application service lifecycle with dependency ordering."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Callable


class LifecycleError(RuntimeError):
    """A lifecycle transition failed."""


class ServiceState(str, Enum):
    REGISTERED = "registered"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class _Service:
    name: str
    start: Callable[[], object]
    stop: Callable[[], object]
    dependencies: tuple[str, ...]


class ServiceLifecycle:
    """Start dependencies first and stop services in reverse dependency order.

    Callbacks are trusted application wiring, not user-provided executable data.
    A failed startup rolls back only services that completed startup.
    """

    def __init__(self) -> None:
        self._lock = RLock()
        self._services: dict[str, _Service] = {}
        self._states: dict[str, ServiceState] = {}
        self._order: list[str] = []
        self._started: list[str] = []
        self._transition = "idle"

    def register(
        self,
        name: str,
        *,
        start: Callable[[], object],
        stop: Callable[[], object],
        depends_on: tuple[str, ...] = (),
    ) -> None:
        if not isinstance(name, str) or not name or name != name.strip() or len(name) > 128:
            raise ValueError("service name must be a non-empty trimmed identifier")
        if not callable(start) or not callable(stop):
            raise TypeError("service start and stop must be callable")
        if not isinstance(depends_on, tuple) or any(
            not isinstance(item, str) or not item or item == name for item in depends_on
        ):
            raise ValueError("dependencies must be a tuple of other service names")
        with self._lock:
            if self._transition != "idle":
                raise LifecycleError("services cannot be registered after lifecycle startup")
            if name in self._services:
                raise ValueError(f"service already registered: {name}")
            self._services[name] = _Service(name, start, stop, depends_on)
            self._states[name] = ServiceState.REGISTERED

    def _ordered(self) -> list[str]:
        order: list[str] = []
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(name: str) -> None:
            if name in visited:
                return
            if name in visiting:
                raise LifecycleError("service dependency cycle detected")
            service = self._services.get(name)
            if service is None:
                raise LifecycleError(f"unknown service dependency: {name}")
            visiting.add(name)
            for dependency in service.dependencies:
                visit(dependency)
            visiting.remove(name)
            visited.add(name)
            order.append(name)

        for name in self._services:
            visit(name)
        return order

    def start(self) -> dict[str, object]:
        with self._lock:
            if self._transition == "running":
                return self.snapshot()
            if self._transition != "idle":
                raise LifecycleError(f"cannot start while lifecycle is {self._transition}")
            order = self._ordered()
            self._transition = "starting"
        try:
            for name in order:
                with self._lock:
                    self._states[name] = ServiceState.STARTING
                try:
                    self._services[name].start()
                except Exception:
                    with self._lock:
                        self._states[name] = ServiceState.FAILED
                    raise
                with self._lock:
                    self._states[name] = ServiceState.RUNNING
                    self._started.append(name)
            with self._lock:
                self._order = order
                self._transition = "running"
            return self.snapshot()
        except Exception as exc:
            self._stop_started()
            with self._lock:
                self._transition = "failed"
            raise LifecycleError("service startup failed; completed services were rolled back") from exc

    def _stop_started(self) -> list[str]:
        errors: list[str] = []
        with self._lock:
            started = list(reversed(self._started))
            self._started.clear()
        for name in started:
            with self._lock:
                self._states[name] = ServiceState.STOPPING
            try:
                self._services[name].stop()
            except Exception:
                errors.append(name)
                with self._lock:
                    self._states[name] = ServiceState.FAILED
            else:
                with self._lock:
                    self._states[name] = ServiceState.STOPPED
        return errors

    def shutdown(self) -> dict[str, object]:
        with self._lock:
            if self._transition in {"stopped", "idle"}:
                if self._transition == "idle":
                    self._transition = "stopped"
                return self.snapshot()
            if self._transition == "stopping":
                return self.snapshot()
            if self._transition not in {"running", "failed"}:
                raise LifecycleError(f"cannot stop while lifecycle is {self._transition}")
            self._transition = "stopping"
        errors = self._stop_started()
        with self._lock:
            self._transition = "stopped" if not errors else "failed"
        result = self.snapshot()
        if errors:
            result["shutdown_errors"] = errors
        return result

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "state": self._transition,
                "services": {
                    name: self._states[name].value for name in self._services
                },
                "startup_order": list(self._order),
                "started_count": len(self._started),
            }
