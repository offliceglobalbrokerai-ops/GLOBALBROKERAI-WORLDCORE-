"""Kernel façade coordinating lifecycle, policy, persistence and events."""

from dataclasses import dataclass
from typing import Any
from functools import wraps
from pathlib import Path
import re
from threading import RLock


from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.config import KernelConfigManager
from worldcore.kernel.tenant_config import KernelTenantConfigManager
from worldcore.kernel.health import KernelHealthMonitor
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.store import KernelStore
from worldcore.kernel.resources import ResourceManager
from worldcore.kernel.self_doctor import KernelSelfDoctor
from worldcore.kernel.repair_planner import KernelRepairPlanner
from worldcore.kernel.snapshot_codec import KernelAeadSnapshotCodec
from worldcore.kernel.recovery import KernelRecoveryManager
from worldcore.kernel.licensing import (
    KernelLicenseManager,
    KernelLicenseVerifier,
    LicenseVerification,
)
from worldcore.kernel.revocation import KernelLicenseRevocationVerifier


def _lifecycle_synchronized(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._lifecycle_lock:
            if self._closed:
                raise RuntimeError("kernel instance is closed")
            return method(self, *args, **kwargs)
    return wrapped


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


class Kernel:
    """Local kernel service; module registration remains declarative and inert."""

    def __init__(
        self,
        database_path: str | Path = "data/worldcore.db",
        *,
        license_verifier: KernelLicenseVerifier | None = None,
        license_revocation_verifier: KernelLicenseRevocationVerifier | None = None,
        repair_snapshot_codec: Any | None = None,
    ) -> None:
        self._lifecycle_lock = RLock()
        self._closed = False
        self.registry = ModuleRegistry()
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        self.store = KernelStore(database_path)
        self.config = KernelConfigManager(self.store)
        self.tenant_config = KernelTenantConfigManager(self.store, self.events)
        self.resources = ResourceManager()
        self.health = KernelHealthMonitor(self)
        self.self_doctor = KernelSelfDoctor(self)
        configured_snapshot_codec = (
            repair_snapshot_codec
            if repair_snapshot_codec is not None
            else KernelAeadSnapshotCodec.from_environment()
        )
        self.repair_planner = KernelRepairPlanner(
            self, snapshot_codec=configured_snapshot_codec,
        )
        self.recovery_manager = KernelRecoveryManager(self)
        self.license_manager = (
            KernelLicenseManager(
                license_verifier, revocation_verifier=license_revocation_verifier
            )
            if license_verifier is not None else None
        )
        try:
            self._restore()
            saved_license = self.config.get("kernel.license.document")
            if self.license_manager is not None:
                saved_revocations = self.config.get("kernel.license.revocations")
                self.license_manager = KernelLicenseManager(
                    license_verifier,
                    saved_license["value"] if saved_license is not None else None,
                    revocation_verifier=license_revocation_verifier,
                    revocation_document=(
                        saved_revocations["value"] if saved_revocations is not None else None
                    ),
                )
        except Exception:
            self._closed = True
            raise

    @property
    def is_closed(self) -> bool:
        """Return whether this Kernel façade has been closed."""
        with self._lifecycle_lock:
            return self._closed

    def close(self) -> None:
        """Close this Kernel façade and reject subsequent public operations.

        KernelStore opens short-lived SQLite connections per operation, so there
        is no persistent database handle to leak or close here.
        """
        with self._lifecycle_lock:
            self._closed = True

    def __enter__(self) -> "Kernel":
        with self._lifecycle_lock:
            if self._closed:
                raise RuntimeError("kernel instance is closed")
            return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    @_lifecycle_synchronized
    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = (),
        dependency_constraints: dict[str, str] | None = None,
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies),
            dependencies=dependencies, dependency_constraints=dependency_constraints,
        )
        event = Event(
            "kernel.module.registered",
            {
                "module_id": module_id,
                "version": version,
                "dependencies": list(entry.dependencies),
                "dependency_constraints": dict(entry.dependency_constraints),
            },
        )
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
            )
        except Exception:
            self.registry.unregister(module_id)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def enable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.enable(module_id)
        event = Event("kernel.module.enabled", {"module_id": module_id})
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
            )
        except Exception:
            if previous is not None:
                self.registry.restore(module_id, previous.state)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def disable_module(self, module_id: str) -> RegisteredModule:
        previous = self.registry.get(module_id)
        entry = self.registry.disable(module_id)
        event = Event("kernel.module.disabled", {"module_id": module_id})
        try:
            inserted = self.store.save_module_with_event(
                entry.module_id, entry.version, entry.state.value, entry.dependencies,
                event_id=event.event_id, event_name=event.name, payload=event.payload,
                occurred_at=event.occurred_at.isoformat(),
                dependency_constraints=entry.dependency_constraints,
            )
        except Exception:
            if previous is not None:
                self.registry.restore(module_id, previous.state)
            raise
        if inserted:
            self.events.publish(event)
        return entry

    @_lifecycle_synchronized
    def grant_capability(self, module_id: str, capability: str) -> bool:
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
            occurred_at=event.occurred_at.isoformat(),
        )
        if changed:
            self.policy.grant(module_id, capability)
        if inserted:
            self.events.publish(event)
        return changed

    @_lifecycle_synchronized
    def revoke_capability(self, module_id: str, capability: str) -> bool:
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
            occurred_at=event.occurred_at.isoformat(),
        )
        if changed:
            self.policy.revoke(module_id, capability)
        if inserted:
            self.events.publish(event)
        return changed


    @_lifecycle_synchronized
    def set_tenant_config(
        self, tenant_id: str, key: str, value: object, *, actor_id: str = "system",
    ) -> dict[str, object]:
        """Persist a validated setting isolated to one tenant and audit the change."""
        return self.tenant_config.set(tenant_id, key, value, actor_id=actor_id)

    @_lifecycle_synchronized
    def get_tenant_config(self, tenant_id: str, key: str) -> dict[str, object] | None:
        """Read a setting only from the explicitly selected tenant namespace."""
        return self.tenant_config.get(tenant_id, key)

    @_lifecycle_synchronized
    def list_tenant_config(self, tenant_id: str) -> list[dict[str, object]]:
        """List settings belonging only to the explicitly selected tenant."""
        return self.tenant_config.list(tenant_id)

    @_lifecycle_synchronized
    def delete_tenant_config(
        self, tenant_id: str, key: str, *, actor_id: str = "system",
    ) -> bool:
        """Delete one tenant setting and append an atomic audit record."""
        return self.tenant_config.delete(tenant_id, key, actor_id=actor_id)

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
    def unregister_module(self, module_id: str) -> RegisteredModule:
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
            )
            if not deleted:
                raise KeyError(f"unknown module: {module_id}")
        except Exception:
            self.registry.register(
                ModuleDescriptor(entry.module_id, entry.version, entry.dependencies),
                dependencies=entry.dependencies,
                dependency_constraints=dict(entry.dependency_constraints),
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
    def install_license(
        self,
        document: object,
        *,
        tenant_id: str | None = None,
    ) -> LicenseVerification:
        """Verify and persist a signed license envelope; invalid documents fail closed."""
        if self.license_manager is None:
            raise RuntimeError("Kernel license verification is not configured")
        result = self.license_manager.verify_document(
            document, tenant_id=tenant_id
        )
        if not result.valid:
            self.record_event(
                "kernel.license.install_rejected",
                {"reason": result.reason},
            )
            raise PermissionError(f"license rejected: {result.reason}")
        self.config.set("kernel.license.document", document)
        installed = self.license_manager.install(document, tenant_id=tenant_id)
        if not installed.valid:
            raise RuntimeError("license verification changed during installation")
        self.record_event(
            "kernel.license.installed",
            {
                "license_id": installed.license_id,
                "edition": installed.edition,
                "customer_id": installed.customer_id,
                "tenant_id": installed.tenant_id,
                "expires_at": installed.expires_at,
            },
        )
        return installed

    @_lifecycle_synchronized
    def install_license_revocations(self, document: object):
        """Install and persist a newer signed offline revocation snapshot."""
        if self.license_manager is None:
            raise RuntimeError("Kernel license verification is not configured")
        candidate = self.license_manager.verify_revocations(document)
        if candidate is None:
            raise RuntimeError("Kernel license revocation verification is not configured")
        if not candidate.valid:
            self.record_event(
                "kernel.license.revocations_rejected", {"reason": candidate.reason}
            )
            raise PermissionError(f"revocation manifest rejected: {candidate.reason}")
        self.config.set("kernel.license.revocations", document)
        installed = self.license_manager.install_revocations(document)
        if installed is None or not installed.valid:
            raise RuntimeError("revocation manifest changed during installation")
        self.record_event(
            "kernel.license.revocations_installed",
            {"sequence": installed.sequence, "revoked_count": len(installed.revoked_license_ids)},
        )
        return installed

    @_lifecycle_synchronized
    def require_license_feature(
        self,
        feature: str,
        *,
        tenant_id: str | None = None,
    ) -> None:
        """Enforce a signed commercial entitlement at an operation boundary."""
        if self.license_manager is None:
            reason = "license_verification_not_configured"
        else:
            result = self.license_manager.verify_feature(
                feature, tenant_id=tenant_id
            )
            if result.valid:
                self.record_event(
                    "kernel.license.feature_authorized",
                    {"feature": feature, "license_id": result.license_id},
                )
                return
            reason = result.reason
        self.record_event(
            "kernel.license.feature_denied",
            {"feature": feature, "reason": reason},
        )
        raise PermissionError(f"licensed feature required: {feature} ({reason})")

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
