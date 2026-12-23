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
from worldcore.kernel.atomic import persist_mutation


def _serialized_mutation(method):
    """Serialize kernel mutations so registry and persistence stay ordered."""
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
        self.config = KernelConfigManager(self.store, self._commit_config_mutation)
        self.health = KernelHealthMonitor(self)
        storage_status = self.store.integrity_check()
        if not storage_status["ok"]:
            raise RuntimeError(
                "kernel SQLite integrity check failed; refusing startup"
            )
        audit_status = self.store.audit_integrity()
        if not audit_status["ok"]:
            raise RuntimeError(
                "kernel audit integrity check failed; refusing startup"
            )
        self._restore()

    @_serialized_mutation
    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = (),
        *, actor_id: str = "system",
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies), dependencies=dependencies
        )
        event = Event(
            "kernel.module.registered",
            {"module_id": module_id, "version": version},
        )
        try:
            committed = self._commit_mutation(
                event,
                (
                    "save_module", entry.module_id, entry.version,
                    entry.state.value, entry.dependencies,
                ),
                actor_id=actor_id,
            )
        except Exception:
            self.registry.unregister(entry.module_id)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def enable_module(self, module_id: str, *, actor_id: str = "system") -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.enable(module_id)
        event = Event("kernel.module.enabled", {"module_id": module_id})
        try:
            committed = self._commit_mutation(
                event, ("save_module", entry.module_id, entry.version, entry.state.value, entry.dependencies),
                actor_id=actor_id,
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def disable_module(self, module_id: str, *, actor_id: str = "system") -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.disable(module_id)
        event = Event("kernel.module.disabled", {"module_id": module_id})
        try:
            committed = self._commit_mutation(
                event, ("save_module", entry.module_id, entry.version, entry.state.value, entry.dependencies),
                actor_id=actor_id,
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def grant_capability(
        self, module_id: str, capability: str, *, actor_id: str = "system"
    ) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.grant(module_id, capability)
        if changed:
            event = Event(
                "kernel.capability.granted",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self._commit_mutation(
                    event, ("save_grant", module_id, capability), actor_id=actor_id
                )
            except Exception:
                self.policy.revoke(module_id, capability)
                raise
            self._publish_committed(event, committed)
        return changed

    @_serialized_mutation
    def revoke_capability(
        self, module_id: str, capability: str, *, actor_id: str = "system"
    ) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.revoke(module_id, capability)
        if changed:
            event = Event(
                "kernel.capability.revoked",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self._commit_mutation(
                    event, ("delete_grant", module_id, capability), actor_id=actor_id
                )
            except Exception:
                self.policy.grant(module_id, capability)
                raise
            self._publish_committed(event, committed)
        return changed

    @_serialized_mutation
    def unregister_module(
        self, module_id: str, *, actor_id: str = "system"
    ) -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        entry = self.registry.unregister(module_id)
        grants = self.policy.list_grants(module_id).get(module_id, [])
        self.policy.revoke_all(module_id)
        event = Event("kernel.module.unregistered", {"module_id": module_id})
        try:
            committed = self._commit_mutation(
                event, ("delete_module", module_id), actor_id=actor_id
            )
        except Exception:
            self.registry.register(
                ModuleDescriptor(entry.module_id, entry.version, entry.dependencies),
                dependencies=entry.dependencies,
            )
            if entry.state is not ModuleState.REGISTERED:
                self.registry.restore(module_id, entry.state)
            for capability in grants:
                self.policy.grant(module_id, capability)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def require_capability(
        self, module_id: str, capability: str, *, actor_id: str = "system"
    ) -> None:
        """Authorize an operation only for an enabled module with an explicit grant."""
        entry = self.registry.get(module_id)
        if entry is None:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {
                        "module_id": module_id,
                        "capability": capability,
                        "reason": "unknown_module",
                    },
                ),
                actor_id=actor_id,
            )
            raise PermissionError(f"unknown module: {module_id}")
        if entry.state is not ModuleState.ENABLED:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {
                        "module_id": module_id,
                        "capability": capability,
                        "reason": "module_not_enabled",
                    },
                ), actor_id=actor_id
            )
            raise PermissionError(f"module is not enabled: {module_id}")
        if not self.policy.is_allowed(module_id, capability):
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {
                        "module_id": module_id,
                        "capability": capability,
                        "reason": "grant_missing",
                    },
                ), actor_id=actor_id
            )
            raise PermissionError(f"capability not granted: {capability}")
        self._emit(
            Event(
                "kernel.capability.authorized",
                {"module_id": module_id, "capability": capability},
            ), actor_id=actor_id
            )

    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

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

    def commit_lifecycle_mutation(
        self, event: Event, operation: tuple, *, actor_id: str = "system"
    ) -> bool:
        """Atomically persist lifecycle state and its attributed audit event."""
        return persist_mutation(
            self.store, operation, event.event_id, event.name,
            event.payload, event.occurred_at.isoformat(), actor_id,
        )


    def _commit_config_mutation(
        self, operation: tuple, event_name: str, payload: dict[str, object],
        actor_id: str = "system",
    ) -> bool:
        """Persist a configuration change and its audit event atomically."""
        with self._mutation_lock:
            event = Event(event_name, payload)
            committed = self.commit_lifecycle_mutation(
                event, operation, actor_id=actor_id
            )
            if committed:
                self.events.publish(event)
            return committed

    def _commit_mutation(
        self, event: Event, operation: tuple, *, actor_id: str = "system"
    ) -> bool:
        return self.commit_lifecycle_mutation(event, operation, actor_id=actor_id)

    def _publish_committed(self, event: Event, committed: bool) -> None:
        if committed:
            self.events.publish(event)

    def _emit(self, event: Event, *, actor_id: str = "system") -> None:
        self.store.append_event(
            event.event_id, event.name, event.payload, event.occurred_at.isoformat(),
            actor_id=actor_id,
        )
        self.events.publish(event)

    def _persist(self, entry: RegisteredModule) -> None:
        self.store.save_module(
            entry.module_id, entry.version, entry.state.value, entry.dependencies
        )

    def _restore(self) -> None:
        """Restore persisted metadata in dependency order and fail closed on corruption."""
        saved = self.store.list_modules()
        pending = {item["module_id"]: item for item in saved}
        if len(pending) != len(saved):
            raise RuntimeError("Persisted kernel contains duplicate module identifiers")

        # Register only after every dependency is present; database sort order is irrelevant.
        while pending:
            progressed = False
            for module_id, item in tuple(pending.items()):
                dependencies = tuple(item["dependencies"])
                if all(self.registry.get(dependency) is not None for dependency in dependencies):
                    self.registry.register(
                        ModuleDescriptor(module_id, item["version"], dependencies),
                        dependencies=dependencies,
                    )
                    pending.pop(module_id)
                    progressed = True
            if not progressed:
                unresolved = ", ".join(sorted(pending))
                raise RuntimeError(
                    "Persisted kernel modules contain missing dependencies or a cycle: "
                    + unresolved
                )

        # Validate all persisted states before applying any enabled state.
        states: dict[str, ModuleState] = {}
        for item in saved:
            try:
                states[item["module_id"]] = ModuleState(item["state"])
            except ValueError as exc:
                raise RuntimeError(
                    f"Persisted kernel module has an invalid state: {item['module_id']}"
                ) from exc

        for module_id, state in states.items():
            if state is ModuleState.DISABLED:
                self.registry.restore(module_id, state)

        pending_enabled = {
            module_id for module_id, state in states.items()
            if state is ModuleState.ENABLED
        }
        while pending_enabled:
            progressed = False
            for module_id in tuple(sorted(pending_enabled)):
                module = self.registry.get(module_id)
                if all(
                    self.registry.get(dependency).state is ModuleState.ENABLED
                    for dependency in module.dependencies
                ):
                    self.registry.restore(module_id, ModuleState.ENABLED)
                    pending_enabled.remove(module_id)
                    progressed = True
            if not progressed:
                raise RuntimeError(
                    "Persisted enabled modules violate dependency state ordering: "
                    + ", ".join(sorted(pending_enabled))
                )

        for module_id, capability in self.store.list_grants():
            if self.registry.get(module_id) is None:
                raise RuntimeError(
                    f"Persisted capability grant references unknown module: {module_id}"
                )
            self.policy.grant(module_id, capability)
