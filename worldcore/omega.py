"""OMEGA supervisory control plane for WORLDCORE module lifecycle."""

from __future__ import annotations

from functools import wraps
from typing import Any

from worldcore.kernel import Kernel, ModuleState, ModuleDescriptor
from worldcore.kernel.events import Event
from worldcore.component_registry import list_pinned_components
from worldcore.agents import AgentFleet


def _serialized_omega_mutation(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.kernel._mutation_lock:
            return method(self, *args, **kwargs)
    return wrapped


class OmegaControlPlane:
    """Central, persistent control surface over the kernel's declarative modules.

    OMEGA is the supervisory authority for lifecycle requests made through its
    API. The kernel remains the enforcement and persistence mechanism. Neither
    layer imports or executes module code.
    """

    module_id = "worldcore.omega"
    version = "1.0.0"

    def __init__(self, kernel: Kernel) -> None:
        self.kernel = kernel
        self._services: dict[str, object] = {}
        agent_database_path = (
            ":memory:"
            if kernel.store.database_path == ":memory:"
            else f"{kernel.store.database_path}.agents.sqlite3"
        )
        self.agent_fleet = AgentFleet(
            max_concurrency=4, database_path=agent_database_path
        )
        current = kernel.registry.get(self.module_id)
        if current is None:
            current = kernel.register_module(self.module_id, self.version)
        if current.state is not ModuleState.ENABLED:
            kernel.enable_module(self.module_id)

    async def submit_agent_task(
        self, task_id: str, agent_id: str, objective: str, *,
        tenant_id: str, owner_id: str,
    ):
        """Submit a durable specialist task with explicit tenant ownership."""
        self._require_authority()
        return await self.agent_fleet.submit(
            task_id, agent_id, objective, tenant_id=tenant_id, owner_id=owner_id
        )

    async def run_agent_tasks(self):
        """Run queued specialist tasks using only explicitly registered handlers."""
        self._require_authority()
        return await self.agent_fleet.run_pending()

    def list_agent_tasks(
        self, *, tenant_id: str, owner_id: str, limit: int = 100
    ):
        """Return only tasks visible to the explicitly selected owner and tenant."""
        self._require_authority()
        return self.agent_fleet.store.list_tasks(
            limit, tenant_id=tenant_id, owner_id=owner_id
        )

    def get_agent_task(self, task_id: str, *, tenant_id: str, owner_id: str):
        """Return a task only when both tenant and owner match."""
        self._require_authority()
        return self.agent_fleet.store.get_task(
            task_id, tenant_id=tenant_id, owner_id=owner_id
        )

    async def cancel_agent_task(
        self, task_id: str, *, tenant_id: str, owner_id: str
    ):
        """Cancel only an active task belonging to the authenticated owner."""
        self._require_authority()
        return await self.agent_fleet.cancel_task(
            task_id, tenant_id=tenant_id, owner_id=owner_id
        )

    def list_agent_task_events(
        self, task_id: str, *, tenant_id: str, owner_id: str, limit: int = 100
    ):
        """Return lifecycle audit events only to the matching task owner."""
        self._require_authority()
        if self.agent_fleet.store.get_task(
            task_id, tenant_id=tenant_id, owner_id=owner_id
        ) is None:
            return []
        return self.agent_fleet.store.list_task_events(
            task_id, tenant_id=tenant_id, owner_id=owner_id, limit=limit
        )

    def status(self) -> dict[str, Any]:
        """Return operational state without implying deployment certification."""
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

        health = self.kernel.health.report()
        modules = self.kernel.list_modules()
        services = {
            name: {
                "initialized": service is not None,
                "implementation": type(service).__name__ if service is not None else None,
            }
            for name, service in sorted(self._services.items())
        }
        fleet_status = self.agent_fleet.status()
        return {
            "authority": {
                "module_id": self.module_id,
                "version": self.version,
                "state": authority.state.value,
            },
            "health": health,
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                }
                for item in modules
            ],
            "module_count": len(modules),
            "enabled_count": sum(item.state is ModuleState.ENABLED for item in modules),
            "readiness": "development",
            "production_ready": False,
            "module_execution_mode": "declarative_metadata_only",
            "services": services,
            "agent_fleet": fleet_status,
            "agent_count": fleet_status["agent_count"],
            "external_components": list_pinned_components(),
            "external_component_count": len(list_pinned_components()),
            "service_count": len(services),
            "initialized_service_count": sum(
                1 for service in services.values() if service["initialized"]
            ),
        }

    def bind_services(self, services: dict[str, object]) -> None:
        """Register references to already constructed app services for visibility.

        This records service presence only. It does not start, execute, or certify
        the health of the referenced services.
        """
        self._require_authority()
        if not isinstance(services, dict):
            raise TypeError("services must be a mapping")
        normalized: dict[str, object] = {}
        for name, service in services.items():
            if not isinstance(name, str) or not name or not name.replace("_", "").isalnum():
                raise ValueError("service names must be non-empty alphanumeric identifiers")
            if service is None:
                raise ValueError(f"service {name!r} is not initialized")
            normalized[name] = service
        self._services = normalized

    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ):
        """Register declarative module metadata under OMEGA authority."""
        self._require_authority()
        return self.kernel.register_module(module_id, version, dependencies)

    @_serialized_omega_mutation
    def register_plugin(self, manifest):
        """Register declarative plugin metadata and audit it in one transaction."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is None:
            raise RuntimeError("Plugin Engine is not bound to OMEGA")
        registered = plugin_engine.register(manifest)
        entry = self.kernel.registry.get(registered.plugin_id)
        event = Event("kernel.plugin.registered", {"plugin_id": registered.plugin_id})
        try:
            committed = self.kernel.commit_lifecycle_mutation(
                event,
                ("register_plugin", registered.plugin_id, registered.version,
                 registered.description, registered.permissions,
                 entry.state.value, entry.dependencies),
                actor_id="omega",
            )
        except Exception:
            plugin_engine.unregister(registered.plugin_id)
            raise
        if committed:
            self.kernel.publish_committed_event(event, committed=committed)
        return registered

    @_serialized_omega_mutation
    def unregister_module(self, module_id: str):
        """Remove a plugin and its grants/manifests with one audited commit."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            entry = self.kernel.registry.get(module_id)
            grants = self.kernel.policy.list_grants(module_id).get(module_id, [])
            manifest = plugin_engine.unregister(module_id)
            event = Event("kernel.plugin.unregistered", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("delete_plugin", module_id), actor_id="omega"
                )
            except Exception:
                self.kernel.registry.register(
                    ModuleDescriptor(module_id, entry.version, entry.dependencies),
                    dependencies=entry.dependencies,
                )
                if entry.state is not ModuleState.REGISTERED:
                    self.kernel.registry.restore(module_id, entry.state)
                plugin_engine.restore_manifest(manifest)
                for capability in grants:
                    self.kernel.policy.grant(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.unregister_module(module_id)

    @_serialized_omega_mutation
    def enable_module(self, module_id: str):
        """Enable a plugin under OMEGA and commit its state with the audit event."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            previous = self.kernel.registry.get(module_id)
            entry = plugin_engine.enable(module_id)
            event = Event("kernel.plugin.enabled", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event,
                    ("save_module", entry.module_id, entry.version,
                     entry.state.value, entry.dependencies),
                    actor_id="omega",
                )
            except Exception:
                self.kernel.registry.restore(module_id, previous.state)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.enable_module(module_id)

    @_serialized_omega_mutation
    def disable_module(self, module_id: str):
        """Disable a plugin under OMEGA and commit its state with the audit event."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            previous = self.kernel.registry.get(module_id)
            entry = plugin_engine.disable(module_id)
            event = Event("kernel.plugin.disabled", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event,
                    ("save_module", entry.module_id, entry.version,
                     entry.state.value, entry.dependencies),
                    actor_id="omega",
                )
            except Exception:
                self.kernel.registry.restore(module_id, previous.state)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.disable_module(module_id)

    @_serialized_omega_mutation
    def grant_capability(self, module_id: str, capability: str) -> bool:
        """Grant a declared plugin permission through an atomic OMEGA commit."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = not self.kernel.policy.is_allowed(module_id, capability)
            if not changed:
                return False
            plugin_engine.grant_permission(module_id, capability)
            event = Event(
                "kernel.capability.granted",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("save_grant", module_id, capability), actor_id="omega"
                )
            except Exception:
                plugin_engine.revoke_permission(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return True
        return self.kernel.grant_capability(module_id, capability)

    @_serialized_omega_mutation
    def revoke_capability(self, module_id: str, capability: str) -> bool:
        """Revoke a plugin permission through an atomic OMEGA commit."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = plugin_engine.revoke_permission(module_id, capability)
            if not changed:
                return False
            event = Event(
                "kernel.capability.revoked",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("delete_grant", module_id, capability), actor_id="omega"
                )
            except Exception:
                plugin_engine.grant_permission(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return True
        return self.kernel.revoke_capability(module_id, capability)

    def _require_authority(self) -> None:
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

    def _reject_self_control(self, module_id: str) -> None:
        if module_id == self.module_id:
            raise ValueError("OMEGA cannot disable or reconfigure its own control authority")
