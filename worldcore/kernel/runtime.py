"""Kernel façade coordinating lifecycle, policy, persistence and events."""

from dataclasses import dataclass
from functools import wraps
from pathlib import Path
import re
from threading import RLock


def _lifecycle_synchronized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lifecycle_lock:
            if getattr(self, "_closed", False):
                raise RuntimeError("kernel is closed")
            return method(self, *args, **kwargs)
    return wrapped

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.config import KernelConfigManager
from worldcore.kernel.health import KernelHealthMonitor
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.store import KernelStore
from worldcore.kernel.resources import ResourceManager


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


class Kernel:
    """Local kernel service; module registration remains declarative and inert."""

    API_VERSION = "1.0.0"

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self._lifecycle_lock = RLock()
        self._closed = False
        self.registry = ModuleRegistry(kernel_api_version=self.API_VERSION)
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        self.store = KernelStore(database_path)
        try:
            self.config = KernelConfigManager(self.store)
            self.resources = ResourceManager()
            self.health = KernelHealthMonitor(self)
            self._restore()
        except BaseException:
            self.store.close()
            raise

    @_lifecycle_synchronized
    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = (),
        dependency_constraints: dict[str, str] | None = None, *,
        kernel_api_constraint: str = "*", actor_id: str = "system",
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies),
            dependencies=dependencies, dependency_constraints=dependency_constraints,
            kernel_api_constraint=kernel_api_constraint,
        )
        event = Event(
            "kernel.module.registered",
            {
                "module_id": module_id,
                "version": version,
                "dependencies": list(entry.dependencies),
                "dependency_constraints": dict(entry.dependency_constraints),
                "kernel_api_constraint": entry.kernel_api_constraint,
            },
        )
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
                kernel_api_constraint=entry.kernel_api_constraint, actor_id=actor_id,
            )
        except Exception:
            self.registry.unregister(module_id)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def enable_module(self, module_id: str, *, actor_id: str = "system") -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.enable(module_id)
        event = Event("kernel.module.enabled", {"module_id": module_id})
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
                kernel_api_constraint=entry.kernel_api_constraint, actor_id=actor_id,
            )
        except Exception:
            if previous is not None:
                self.registry.restore(module_id, previous.state)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def disable_module(self, module_id: str, *, actor_id: str = "system") -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.disable(module_id)
        event = Event("kernel.module.disabled", {"module_id": module_id})
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
                kernel_api_constraint=entry.kernel_api_constraint, actor_id=actor_id,
            )
        except Exception:
            if previous is not None:
                self.registry.restore(module_id, previous.state)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def grant_capability(
        self, module_id: str, capability: str, *, actor_id: str = "system"
    ) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        CapabilityPolicy._validate(module_id, capability)
        event = Event(
            "kernel.capability.granted",
            {"module_id": module_id, "capability": capability},
        )
        changed, inserted = self.store.mutate_module_grant_with_event(
            module_id, capability, grant=True,
            event_id=event.event_id, event_name=event.name, payload=event.payload,
            occurred_at=event.occurred_at.isoformat(), actor_id=actor_id,
        )
        if changed:
            self.policy.grant(module_id, capability)
        if inserted:
            self.events.publish(event)
        return changed

    @_lifecycle_synchronized
    def revoke_capability(
        self, module_id: str, capability: str, *, actor_id: str = "system"
    ) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        CapabilityPolicy._validate(module_id, capability)
        event = Event(
            "kernel.capability.revoked",
            {"module_id": module_id, "capability": capability},
        )
        changed, inserted = self.store.mutate_module_grant_with_event(
            module_id, capability, grant=False,
            event_id=event.event_id, event_name=event.name, payload=event.payload,
            occurred_at=event.occurred_at.isoformat(), actor_id=actor_id,
        )
        if changed:
            self.policy.revoke(module_id, capability)
        if inserted:
            self.events.publish(event)
        return changed

    @_lifecycle_synchronized
    def grant_tenant_capability(self, tenant_id: str, module_id: str, capability: str) -> bool:
        """Persist a capability grant scoped to exactly one tenant and module."""
        self._validate_tenant_id(tenant_id)
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        CapabilityPolicy._validate(module_id, capability)
        event = Event(
            "kernel.tenant_capability.granted",
            {"tenant_id": tenant_id, "module_id": module_id, "capability": capability},
        )
        changed, inserted = self.store.mutate_tenant_grant_with_event(
            tenant_id, module_id, capability, grant=True,
            event_id=event.event_id, event_name=event.name, payload=event.payload,
            occurred_at=event.occurred_at.isoformat(),
        )
        if inserted:
            self.events.publish(event)
        return changed

    @_lifecycle_synchronized
    def revoke_tenant_capability(self, tenant_id: str, module_id: str, capability: str) -> bool:
        """Revoke only the selected tenant's grant; never affect other tenants."""
        self._validate_tenant_id(tenant_id)
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        CapabilityPolicy._validate(module_id, capability)
        event = Event(
            "kernel.tenant_capability.revoked",
            {"tenant_id": tenant_id, "module_id": module_id, "capability": capability},
        )
        changed, inserted = self.store.mutate_tenant_grant_with_event(
            tenant_id, module_id, capability, grant=False,
            event_id=event.event_id, event_name=event.name, payload=event.payload,
            occurred_at=event.occurred_at.isoformat(),
        )
        if inserted:
            self.events.publish(event)
        return changed

    @_lifecycle_synchronized
    def require_tenant_capability(self, tenant_id: str, module_id: str, capability: str) -> None:
        """Authorize only when this tenant owns an explicit persisted grant."""
        self._validate_tenant_id(tenant_id)
        CapabilityPolicy._validate(module_id, capability)
        entry = self.registry.get(module_id)
        reason = None
        if entry is None:
            reason = "unknown_module"
        elif entry.state is not ModuleState.ENABLED:
            reason = "module_not_enabled"
        elif not self.store.has_tenant_grant(tenant_id, module_id, capability):
            reason = "tenant_grant_missing"
        if reason is not None:
            self.record_event(
                "kernel.tenant_capability.denied",
                {"tenant_id": tenant_id, "module_id": module_id,
                 "capability": capability, "reason": reason},
            )
            if reason == "unknown_module":
                raise PermissionError(f"unknown module: {module_id}")
            if reason == "module_not_enabled":
                raise PermissionError(f"module is not enabled: {module_id}")
            raise PermissionError(f"capability not granted for tenant: {capability}")
        self.record_event(
            "kernel.tenant_capability.authorized",
            {"tenant_id": tenant_id, "module_id": module_id, "capability": capability},
        )

    @staticmethod
    def _validate_tenant_id(tenant_id: str) -> None:
        # Tenant identifiers are opaque selectors, not paths or free-form labels.
        # Keep a bounded ASCII grammar so control characters, separators and
        # visually ambiguous Unicode identities cannot cross the storage boundary.
        if (
            not isinstance(tenant_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", tenant_id)
        ):
            raise ValueError("tenant_id must be a canonical ASCII identifier (1-128 characters)")

    @_lifecycle_synchronized
    def unregister_module(self, module_id: str, *, actor_id: str = "system") -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        entry = self.registry.unregister(module_id)
        previous_grants = self.policy.list_grants(module_id).get(module_id, [])
        self.policy.revoke_all(module_id)
        event = Event("kernel.module.unregistered", {"module_id": module_id})
        try:
            deleted, inserted = self.store.delete_module_with_event(
                module_id, event_id=event.event_id, event_name=event.name,
                payload=event.payload, occurred_at=event.occurred_at.isoformat(),
                actor_id=actor_id,
            )
            if not deleted:
                raise KeyError(f"unknown module: {module_id}")
        except Exception:
            self.registry.register(
                ModuleDescriptor(entry.module_id, entry.version, entry.dependencies),
                dependencies=entry.dependencies,
                dependency_constraints=dict(entry.dependency_constraints),
                kernel_api_constraint=entry.kernel_api_constraint,
            )
            if entry.state is not ModuleState.REGISTERED:
                self.registry.restore(module_id, entry.state)
            for capability in previous_grants:
                self.policy.grant(module_id, capability)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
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

    @_lifecycle_synchronized
    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    @_lifecycle_synchronized
    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

    @_lifecycle_synchronized
    def record_event(self, name: str, payload: dict[str, object], *,
                     actor_id: str = "system", event_id: str | None = None) -> None:
        """Append an attributed, optionally idempotent event to the kernel audit chain."""
        event = Event(name, payload, **({"event_id": event_id} if event_id else {}))
        inserted = self.store.append_event(
            event.event_id, event.name, event.payload, event.occurred_at.isoformat(), actor_id
        )
        if inserted:
            self.events.publish(event)

    @_lifecycle_synchronized
    def list_events(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_events(limit)

    @_lifecycle_synchronized
    def list_audit(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_audit(limit)

    @_lifecycle_synchronized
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
            entry.module_id, entry.version, entry.state.value, entry.dependencies,
            entry.dependency_constraints,
        )

    def close(self) -> None:
        """Close the kernel's persistent store idempotently."""
        with self._lifecycle_lock:
            if self._closed:
                return
            self.store.close()
            self._closed = True

    def __enter__(self) -> "Kernel":
        if self._closed:
            raise RuntimeError("kernel is closed")
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    @_lifecycle_synchronized
    def recover_interrupted_executions(
        self, updated_at: str, *, older_than: str | None = None,
    ) -> int:
        """Recover stale persisted work under the store's cross-process lock."""
        with self.store.exclusive_recovery_lock():
            return self.store.recover_interrupted_executions(
                updated_at, older_than=older_than,
            )

    def _restore(self) -> None:
        saved = self.store.list_modules()
        pending_registration = {item["module_id"]: item for item in saved}
        while pending_registration:
            progressed = False
            for module_id, item in tuple(pending_registration.items()):
                if any(self.registry.get(dependency) is None
                       for dependency in item["dependencies"]):
                    continue
                self.registry.register(
                    ModuleDescriptor(
                        module_id, item["version"], item["dependencies"]
                    ),
                    dependencies=item["dependencies"],
                    dependency_constraints=dict(item.get("dependency_constraints", ())),
                    kernel_api_constraint=item.get("kernel_api_constraint", "*"),
                )
                pending_registration.pop(module_id)
                progressed = True
            if not progressed:
                raise RuntimeError(
                    "Persisted kernel modules contain missing or cyclic dependencies"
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
                    if any(dependency in pending for dependency in dependencies):
                        continue
                    self.registry.restore(module_id, ModuleState.REGISTERED)
                    pending.pop(module_id)
                    progressed = True
                    continue
                try:
                    state = ModuleState(item["state"])
                    self.registry.restore(module_id, state)
                except ValueError as exc:
                    if "requires Kernel API" not in str(exc):
                        continue
                    self.registry.restore(module_id, ModuleState.REGISTERED)
                pending.pop(module_id)
                progressed = True
            if not progressed:
                raise RuntimeError("Persisted kernel module states contain invalid dependencies")
        for module_id, capability in self.store.list_grants():
            if self.registry.get(module_id) is not None:
                self.policy.grant(module_id, capability)
