"""Kernel façade coordinating lifecycle, policy, persistence and events."""

from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from threading import RLock

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.config import KernelConfigManager
from worldcore.kernel.health import KernelHealthMonitor
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.store import KernelStore
from worldcore.kernel.resources import ResourceManager


def _synchronized(method):
    """Serialize compound in-memory and persistent kernel mutations."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._mutation_lock:
            return method(self, *args, **kwargs)
    return wrapped


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


class Kernel:
    """Local kernel service; module registration remains declarative and inert."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self._mutation_lock = RLock()
        self.registry = ModuleRegistry()
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        self.store = KernelStore(database_path)
        self.config = KernelConfigManager(self.store)
        self.resources = ResourceManager()
        self.health = KernelHealthMonitor(self)
        self._restore()

    @_synchronized
    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies), dependencies=dependencies
        )
        event = Event("kernel.module.registered", {"module_id": module_id, "version": version})
        try:
            self.store.save_module_and_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event.event_id, event.name, event.payload, event.occurred_at.isoformat(),
            )
        except Exception:
            self.registry.unregister(module_id)
            raise
        self.events.publish(event)
        return entry

    @_synchronized
    def enable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.enable(module_id)
        event = Event("kernel.module.enabled", {"module_id": module_id})
        try:
            self.store.save_module_and_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event.event_id, event.name, event.payload, event.occurred_at.isoformat(),
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self.events.publish(event)
        return entry

    @_synchronized
    def disable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.disable(module_id)
        event = Event("kernel.module.disabled", {"module_id": module_id})
        try:
            self.store.save_module_and_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event.event_id, event.name, event.payload, event.occurred_at.isoformat(),
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self.events.publish(event)
        return entry

    @_synchronized
    def grant_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.grant(module_id, capability)
        if changed:
            event = Event(
                "kernel.capability.granted",
                {"module_id": module_id, "capability": capability},
            )
            try:
                self.store.save_grant_and_event(
                    module_id, capability, event.event_id, event.name,
                    event.payload, event.occurred_at.isoformat(),
                )
            except Exception:
                self.policy.revoke(module_id, capability)
                raise
            self.events.publish(event)
        return changed

    @_synchronized
    def revoke_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.revoke(module_id, capability)
        if changed:
            event = Event(
                "kernel.capability.revoked",
                {"module_id": module_id, "capability": capability},
            )
            try:
                persisted = self.store.delete_grant_and_event(
                    module_id, capability, event.event_id, event.name,
                    event.payload, event.occurred_at.isoformat(),
                )
                if not persisted:
                    raise RuntimeError("persisted capability grant was missing")
            except Exception:
                self.policy.grant(module_id, capability)
                raise
            self.events.publish(event)
        return changed

    @_synchronized
    def unregister_module(self, module_id: str) -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        entry = self.registry.unregister(module_id)
        grants = self.policy.revoke_all(module_id)
        event = Event("kernel.module.unregistered", {"module_id": module_id})
        try:
            persisted = self.store.delete_module_and_event(
                module_id, event.event_id, event.name, event.payload,
                event.occurred_at.isoformat(),
            )
            if not persisted:
                raise RuntimeError("persisted module was missing")
        except Exception:
            self.registry.register(
                ModuleDescriptor(entry.module_id, entry.version, entry.dependencies),
                dependencies=entry.dependencies,
            )
            self.registry.restore(module_id, entry.state)
            for capability in grants:
                self.policy.grant(module_id, capability)
            raise
        self.events.publish(event)
        return entry

    @_synchronized
    def require_capability(self, module_id: str, capability: str) -> None:
        """Authorize an operation only for an enabled module with an explicit grant."""
        entry = self.registry.get(module_id)
        if entry is None:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "unknown_module"},
                )
            )
            raise PermissionError(f"unknown module: {module_id}")
        if entry.state is not ModuleState.ENABLED:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "module_not_enabled"},
                )
            )
            raise PermissionError(f"module is not enabled: {module_id}")
        if not self.policy.is_allowed(module_id, capability):
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "grant_missing"},
                )
            )
            raise PermissionError(f"capability not granted: {capability}")
        self._emit(
            Event(
                "kernel.capability.authorized",
                {"module_id": module_id, "capability": capability},
            )
        )

    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

    @_synchronized
    def record_event(self, name: str, payload: dict[str, object], *,
                     actor_id: str = "system", event_id: str | None = None) -> None:
        """Append an attributed, optionally idempotent event to the kernel audit chain."""
        event = Event(name, payload, **({"event_id": event_id} if event_id else {}))
        inserted = self.store.append_event(
            event.event_id, event.name, event.payload, event.occurred_at.isoformat(), actor_id
        )
        if inserted:
            self.events.publish(event)

    def list_events(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_events(limit)

    def list_audit(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_audit(limit)

    def audit_integrity(self) -> dict[str, object]:
        return self.store.audit_integrity()

    def _emit(self, event: Event) -> None:
        self.store.append_event(
            event.event_id,
            event.name,
            event.payload,
            event.occurred_at.isoformat(),
        )
        self.events.publish(event)

    def _persist(self, entry: RegisteredModule) -> None:
        self.store.save_module(
            entry.module_id, entry.version, entry.state.value, entry.dependencies
        )

    def _restore(self) -> None:
        saved = self.store.list_modules()
        pending_registration = {item["module_id"]: item for item in saved}
        registered: set[str] = set()
        while pending_registration:
            progressed = False
            for module_id, item in tuple(pending_registration.items()):
                dependencies = set(item["dependencies"])
                missing = dependencies - pending_registration.keys() - registered
                if missing:
                    raise RuntimeError(
                        "Persisted kernel module has unknown dependencies: "
                        + ", ".join(sorted(missing))
                    )
                if not dependencies.issubset(registered):
                    continue
                self.registry.register(
                    ModuleDescriptor(module_id, item["version"], item["dependencies"]),
                    dependencies=item["dependencies"],
                )
                registered.add(module_id)
                pending_registration.pop(module_id)
                progressed = True
            if not progressed:
                unresolved = ", ".join(sorted(pending_registration))
                raise RuntimeError(
                    "Persisted kernel module dependencies contain a cycle: " + unresolved
                )

        pending = {item["module_id"]: item for item in saved}
        while pending:
            progressed = False
            for module_id, item in tuple(pending.items()):
                dependencies = item["dependencies"]
                if item["state"] == "enabled" and any(
                    self.registry.get(dependency).state is not ModuleState.ENABLED
                    for dependency in dependencies
                ):
                    continue
                try:
                    state = ModuleState(item["state"])
                    self.registry.restore(module_id, state)
                except ValueError:
                    continue
                pending.pop(module_id)
                progressed = True
            if not progressed:
                raise RuntimeError("Persisted kernel module states contain invalid dependencies")
        for module_id, capability in self.store.list_grants():
            if self.registry.get(module_id) is not None:
                self.policy.grant(module_id, capability)
