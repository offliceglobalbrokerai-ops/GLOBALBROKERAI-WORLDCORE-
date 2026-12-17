"""In-memory module registry with explicit lifecycle transitions."""

from dataclasses import dataclass
from enum import Enum
from threading import RLock
from typing import Protocol


class ModuleState(str, Enum):
    REGISTERED = "registered"
    ENABLED = "enabled"
    DISABLED = "disabled"


class WorldcoreModule(Protocol):
    module_id: str
    version: str


@dataclass(frozen=True)
class RegisteredModule:
    module_id: str
    version: str
    state: ModuleState = ModuleState.REGISTERED


class ModuleRegistry:
    """Thread-safe registry; registration never executes module code."""

    def __init__(self) -> None:
        self._modules: dict[str, RegisteredModule] = {}
        self._lock = RLock()

    def register(self, module: WorldcoreModule) -> RegisteredModule:
        module_id = getattr(module, "module_id", "")
        version = getattr(module, "version", "")
        if not isinstance(module_id, str) or not module_id.strip():
            raise ValueError("module_id must be a non-empty string")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("version must be a non-empty string")

        with self._lock:
            if module_id in self._modules:
                raise ValueError(f"module already registered: {module_id}")
            entry = RegisteredModule(module_id=module_id, version=version)
            self._modules[module_id] = entry
            return entry

    def enable(self, module_id: str) -> RegisteredModule:
        return self._set_state(module_id, ModuleState.ENABLED)

    def disable(self, module_id: str) -> RegisteredModule:
        return self._set_state(module_id, ModuleState.DISABLED)

    def get(self, module_id: str) -> RegisteredModule | None:
        with self._lock:
            return self._modules.get(module_id)

    def list_modules(self) -> list[RegisteredModule]:
        with self._lock:
            return sorted(self._modules.values(), key=lambda item: item.module_id)

    def _set_state(self, module_id: str, state: ModuleState) -> RegisteredModule:
        with self._lock:
            current = self._modules.get(module_id)
            if current is None:
                raise KeyError(f"unknown module: {module_id}")
            updated = RegisteredModule(
                module_id=current.module_id,
                version=current.version,
                state=state,
            )
            self._modules[module_id] = updated
            return updated
