"""Kernel façade coordinating lifecycle, policy, persistence and events."""

from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.config import KernelConfigManager
from worldcore.kernel.health import KernelHealthMonitor
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.discovery import DiscoveryReport, SystemDiscovery
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.store import KernelStore


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


class Kernel:
    """Local kernel service; module registration remains declarative and inert."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.registry = ModuleRegistry()
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        self.store = KernelStore(database_path)
        self.config = KernelConfigManager(self.store)
        self.health = KernelHealthMonitor(self)
        self.discovery = SystemDiscovery()
        self._lifecycle_lock = RLock()
        self._restore()

    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies), dependencies=dependencies
        )
        self.store.save_module(
            entry.module_id, entry.version, entry.state.value, entry.dependencies
        )
        self._emit(
            Event("kernel.module.registered", {"module_id": module_id, "version": version})
        )
        return entry

    def enable_module(self, module_id: str) -> RegisteredModule:
        return self._transition_module(module_id, ModuleState.ENABLED)

    def disable_module(self, module_id: str) -> RegisteredModule:
        return self._transition_module(module_id, ModuleState.DISABLED)

    def _transition_module(
        self, module_id: str, target_state: ModuleState
    ) -> RegisteredModule:
        """Persist a lifecycle transition and its audit event as one SQLite transaction."""
        with self._lifecycle_lock:
            current = self.registry.get(module_id)
            if current is None:
                raise KeyError(f"unknown module: {module_id}")
            if target_state is ModuleState.ENABLED:
                updated = self.registry.enable(module_id)
                event_name = "kernel.module.enabled"
            elif target_state is ModuleState.DISABLED:
                updated = self.registry.disable(module_id)
                event_name = "kernel.module.disabled"
            else:
                raise ValueError(f"unsupported lifecycle target: {target_state}")

            event = Event(event_name, {"module_id": module_id})
            try:
                self.store.save_module_transition(
                    updated.module_id,
                    updated.version,
                    updated.state.value,
                    updated.dependencies,
                    event.event_id,
                    event.name,
                    event.payload,
                    event.occurred_at.isoformat(),
                )
            except Exception:
                self.registry.restore(module_id, current.state)
                raise

            # Publish only after durable state and audit records have committed.
            self.events.publish(event)
            return updated

    def grant_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.grant(module_id, capability)
        if changed:
            self.store.save_grant(module_id, capability)
            self._emit(
                Event(
                    "kernel.capability.granted",
                    {"module_id": module_id, "capability": capability},
                )
            )
        return changed

    def revoke_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.revoke(module_id, capability)
        if changed:
            self.store.delete_grant(module_id, capability)
            self._emit(
                Event(
                    "kernel.capability.revoked",
                    {"module_id": module_id, "capability": capability},
                )
            )
        return changed

    def unregister_module(self, module_id: str) -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        entry = self.registry.unregister(module_id)
        self.policy.revoke_all(module_id)
        self.store.delete_module(module_id)
        self._emit(Event("kernel.module.unregistered", {"module_id": module_id}))
        return entry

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


    def discover_system(self) -> DiscoveryReport:
        """Build a bounded self-inventory from kernel-owned read-only metadata."""
        with self._lifecycle_lock:
            modules = self.list_modules()
            grants = self.list_capabilities()
            events = self.store.list_events(limit=500)
            configuration = self.config.list()
            health = self.health.report()
            audit = self.audit_integrity()
            snapshot = {
                "modules": [
                    {
                        "module_id": item.module_id,
                        "version": item.version,
                        "state": item.state.value,
                        "dependencies": item.dependencies,
                    }
                    for item in modules
                ],
                "capability_grants": [
                    (module_id, capability)
                    for module_id, capabilities in grants.items()
                    for capability in capabilities
                ],
                "event_names": tuple(sorted({item["name"] for item in events})),
                "configuration_keys": tuple(item["key"] for item in configuration),
                "health": {"ok": bool(health["ok"]), "status": health["status"]},
                "audit_integrity": {"ok": bool(audit["ok"])},
            }
        return self.discovery.inspect(snapshot)

    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

    def record_event(self, name: str, payload: dict[str, object]) -> None:
        self._emit(Event(name, payload))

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
        for item in saved:
            self.registry.register(
                ModuleDescriptor(item["module_id"], item["version"], item["dependencies"]),
                dependencies=item["dependencies"],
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
