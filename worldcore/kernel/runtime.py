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
    """Serialize kernel reads and mutations so memory and durable state stay ordered."""
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._mutation_lock:
            if self._closed:
                raise RuntimeError("kernel is closed")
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
        self._closed = False
        self._event_delivery_failures: list[dict[str, str]] = []
        self.registry = ModuleRegistry()
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        self.store = KernelStore(database_path)
        self.config = KernelConfigManager(
            self.store, self._commit_config_mutation, access_lock=self._mutation_lock
        )
        self.health = KernelHealthMonitor(self)
        try:
            self._restore()
        except Exception:
            self.store.close()
            raise

    @_serialized_mutation
    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies), dependencies=dependencies
        )
        event = Event("kernel.module.registered", {"module_id": module_id, "version": version})
        try:
            committed = self._commit_mutation(
                event, ("save_module", entry.module_id, entry.version, entry.state.value, entry.dependencies)
            )
        except Exception:
            self.registry.unregister(entry.module_id)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def enable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.enable(module_id)
        event = Event("kernel.module.enabled", {"module_id": module_id})
        try:
            committed = self._commit_mutation(
                event, ("save_module", entry.module_id, entry.version, entry.state.value, entry.dependencies)
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def disable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.disable(module_id)
        event = Event("kernel.module.disabled", {"module_id": module_id})
        try:
            committed = self._commit_mutation(
                event, ("save_module", entry.module_id, entry.version, entry.state.value, entry.dependencies)
            )
        except Exception:
            self.registry.restore(module_id, previous.state)
            raise
        self._publish_committed(event, committed)
        return entry

    @_serialized_mutation
    def grant_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.grant(module_id, capability)
        if changed:
            event = Event("kernel.capability.granted", {"module_id": module_id, "capability": capability})
            try:
                committed = self._commit_mutation(event, ("save_grant", module_id, capability))
            except Exception:
                self.policy.revoke(module_id, capability)
                raise
            self._publish_committed(event, committed)
        return changed

    @_serialized_mutation
    def revoke_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.revoke(module_id, capability)
        if changed:
            event = Event("kernel.capability.revoked", {"module_id": module_id, "capability": capability})
            try:
                committed = self._commit_mutation(event, ("delete_grant", module_id, capability))
            except Exception:
                self.policy.grant(module_id, capability)
                raise
            self._publish_committed(event, committed)
        return changed

    @_serialized_mutation
    def unregister_module(self, module_id: str) -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        entry = self.registry.unregister(module_id)
        grants = self.policy.list_grants(module_id).get(module_id, [])
        self.policy.revoke_all(module_id)
        event = Event("kernel.module.unregistered", {"module_id": module_id})
        try:
            committed = self._commit_mutation(event, ("delete_module", module_id))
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
    def require_capability(self, module_id: str, capability: str) -> None:
        """Authorize an operation only for an enabled module with an explicit grant."""
        self.policy.validate(module_id, capability)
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

    @_serialized_mutation
    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    @_serialized_mutation
    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

    @_serialized_mutation
    def record_event(self, name: str, payload: dict[str, object], *,
                     actor_id: str = "system", event_id: str | None = None) -> None:
        """Append an attributed, optionally idempotent event to the kernel audit chain."""
        self._validate_actor_id(actor_id)
        event = Event(
            name, payload, **({"event_id": event_id} if event_id is not None else {})
        )
        inserted = self.store.append_event(
            event.event_id, event.name, event.payload, event.occurred_at.isoformat(), actor_id
        )
        if inserted:
            self._dispatch_committed(event)

    @_serialized_mutation
    def list_events(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_events(limit)

    @_serialized_mutation
    def list_audit(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_audit(limit)

    @_serialized_mutation
    def audit_integrity(self) -> dict[str, object]:
        return self.store.audit_integrity()

    @_serialized_mutation
    def commit_lifecycle_mutation(
        self, event: Event, operation: tuple, *, actor_id: str = "system"
    ) -> bool:
        """Atomically persist lifecycle state and its attributed audit event."""
        if not isinstance(event, Event):
            raise TypeError("event must be a validated Kernel Event")
        self._validate_actor_id(actor_id)
        if not isinstance(operation, tuple) or not operation:
            raise ValueError("kernel mutation operation must be a non-empty tuple")

        action = operation[0]
        if action == "save_module":
            if len(operation) != 5 or not isinstance(operation[1], str):
                raise ValueError("module persistence must match a registered in-memory module")
            entry = self.registry.get(operation[1])
            dependencies = operation[4]
            if (
                entry is None
                or not isinstance(dependencies, (tuple, list))
                or entry.version != operation[2]
                or entry.state.value != operation[3]
                or entry.dependencies != tuple(dependencies)
            ):
                raise ValueError("module persistence does not match the in-memory registry")
        elif action == "register_plugin":
            if len(operation) != 7 or not isinstance(operation[1], str):
                raise ValueError("plugin persistence must match a registered in-memory module")
            entry = self.registry.get(operation[1])
            dependencies = operation[6]
            if (
                entry is None
                or not isinstance(dependencies, (tuple, list))
                or entry.version != operation[2]
                or entry.state.value != operation[5]
                or entry.dependencies != tuple(dependencies)
            ):
                raise ValueError("plugin persistence does not match the in-memory registry")
        elif action in ("save_grant", "delete_grant"):
            if len(operation) != 3 or not isinstance(operation[1], str):
                raise ValueError("capability persistence requires a registered module")
            if self.registry.get(operation[1]) is None:
                raise ValueError("capability persistence references an unknown in-memory module")
            granted = self.policy.is_allowed(operation[1], operation[2])
            if granted != (action == "save_grant"):
                raise ValueError("capability persistence does not match in-memory policy")
        elif action in ("delete_module", "delete_plugin"):
            if len(operation) != 2 or not isinstance(operation[1], str):
                raise ValueError("module removal requires one registered module identifier")
            if self.registry.get(operation[1]) is not None:
                raise ValueError("module removal does not match the in-memory registry")

        return persist_mutation(
            self.store, operation, event.event_id, event.name,
            event.payload, event.occurred_at.isoformat(), actor_id,
        )


    @staticmethod
    def _validate_actor_id(actor_id: str) -> None:
        if (
            not isinstance(actor_id, str)
            or not actor_id.strip()
            or len(actor_id) > 128
            or not actor_id.isprintable()
        ):
            raise ValueError("actor_id must be printable text of 1 to 128 characters")

    def _commit_config_mutation(
        self, operation: tuple, event_name: str, payload: dict[str, object]
    ) -> bool:
        """Persist a configuration change and its audit event atomically."""
        with self._mutation_lock:
            event = Event(event_name, payload)
            committed = self.commit_lifecycle_mutation(
                event, operation, actor_id="system"
            )
            if committed:
                self._dispatch_committed(event)
            return committed

    def _commit_mutation(self, event: Event, operation: tuple) -> bool:
        return self.commit_lifecycle_mutation(event, operation)

    def _publish_committed(self, event: Event, committed: bool) -> None:
        if committed:
            self._dispatch_committed(event)

    def publish_committed_event(self, event: Event, *, committed: bool = True) -> None:
        """Notify in-process subscribers only after the caller's durable commit succeeds."""
        if not isinstance(event, Event):
            raise TypeError("event must be a validated Kernel Event")
        if not isinstance(committed, bool):
            raise TypeError("committed must be a boolean")
        with self._mutation_lock:
            if self._closed:
                raise RuntimeError("kernel is closed")
            if committed:
                self._dispatch_committed(event)

    def _dispatch_committed(self, event: Event) -> None:
        """Dispatch all subscribers and retain bounded diagnostics for failed handlers."""
        try:
            failures = self.events.publish_resilient(event)
        except Exception as exc:
            failures = [{"error": type(exc).__name__}]
        for failure in failures:
            self._event_delivery_failures.append({
                "event_id": event.event_id,
                "event_name": event.name,
                "error": failure["error"],
            })
        del self._event_delivery_failures[:-100]

    def event_delivery_status(self) -> dict[str, object]:
        with self._mutation_lock:
            failures = [dict(item) for item in self._event_delivery_failures]
        return {"ok": not failures, "recent_failures": failures}

    def _emit(self, event: Event) -> None:
        inserted = self.store.append_event(
            event.event_id, event.name, event.payload, event.occurred_at.isoformat()
        )
        if inserted:
            self._dispatch_committed(event)

    def backup_to(self, destination: str | Path) -> Path:
        """Create and verify a consistent SQLite backup of the kernel state."""
        with self._mutation_lock:
            if self._closed:
                raise RuntimeError("kernel is closed")
            return self.store.backup_to(destination)

    @property
    def closed(self) -> bool:
        """Return whether the kernel has released its persistent resources."""
        with self._mutation_lock:
            return self._closed

    def close(self) -> None:
        """Close the kernel's persistent resources after in-flight operations finish."""
        with self._mutation_lock:
            if self._closed:
                return
            self._closed = True
            self.store.close()

    def __enter__(self) -> "Kernel":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _restore(self) -> None:
        """Verify durable state, then restore metadata in dependency order."""
        audit = self.store.audit_integrity()
        if not audit["ok"]:
            raise RuntimeError(
                "Kernel startup refused: persisted event/audit history is invalid "
                f"({audit.get('reason')})"
            )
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

        for manifest in self.store.list_plugin_manifests():
            module = self.registry.get(manifest["plugin_id"])
            if module is None or module.version != manifest["version"]:
                raise RuntimeError(
                    "Persisted plugin manifest does not match its kernel module: "
                    + manifest["plugin_id"]
                )
