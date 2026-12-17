"""Lifecycle manager for explicitly supplied, trusted in-process modules.

This runtime does not import plugin code, execute archive contents, or provide an
OS-level sandbox. Only trusted Python objects supplied by the host application
may be started.
"""

from __future__ import annotations

from threading import RLock
from typing import Protocol

from worldcore.kernel import Kernel, ModuleState


class RuntimeModule(Protocol):
    """Minimal lifecycle contract implemented by a trusted module."""

    module_id: str
    version: str

    def start(self) -> None: ...

    def stop(self) -> None: ...


class PluginRuntime:
    """Start and stop enabled modules after explicit capability authorization."""

    START_CAPABILITY = "runtime.start"

    def __init__(self, kernel: Kernel) -> None:
        self._kernel = kernel
        self._running: dict[str, RuntimeModule] = {}
        self._lock = RLock()

    def start(self, module: RuntimeModule) -> None:
        """Start a registered, enabled, version-matched trusted module."""
        module_id = getattr(module, "module_id", None)
        version = getattr(module, "version", None)
        start = getattr(module, "start", None)
        stop = getattr(module, "stop", None)
        if not isinstance(module_id, str) or not module_id:
            raise ValueError("runtime module must define a non-empty module_id")
        if not isinstance(version, str) or not version:
            raise ValueError("runtime module must define a non-empty version")
        if not callable(start) or not callable(stop):
            raise TypeError("runtime module must provide callable start() and stop()")

        with self._lock:
            if module_id in self._running:
                raise ValueError(f"module is already running: {module_id}")
            registered = self._kernel.registry.get(module_id)
            if registered is None:
                raise KeyError(f"module is not registered: {module_id}")
            if registered.state is not ModuleState.ENABLED:
                raise RuntimeError(f"module is not enabled: {module_id}")
            if registered.version != version:
                raise ValueError(
                    f"module version mismatch for {module_id}: "
                    f"registered={registered.version}, supplied={version}"
                )
            self._kernel.require_capability(module_id, self.START_CAPABILITY)
            start()
            self._running[module_id] = module

    def stop(self, module_id: str) -> bool:
        """Stop a running module; return False when it is not running."""
        with self._lock:
            module = self._running.get(module_id)
            if module is None:
                return False
            module.stop()
            del self._running[module_id]
            return True

    def stop_all(self) -> dict[str, Exception]:
        """Stop in reverse start order and retain entries whose shutdown failed."""
        failures: dict[str, Exception] = {}
        with self._lock:
            for module_id in reversed(tuple(self._running)):
                try:
                    self.stop(module_id)
                except Exception as error:  # noqa: BLE001 - cleanup must continue for other modules
                    failures[module_id] = error
        return failures

    def is_running(self, module_id: str) -> bool:
        with self._lock:
            return module_id in self._running

    def list_running(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._running)
