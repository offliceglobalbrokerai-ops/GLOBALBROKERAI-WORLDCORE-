"""OMEGA supervisory control plane for WORLDCORE module lifecycle."""

from __future__ import annotations

from typing import Any

from worldcore.kernel import Kernel, ModuleState
from worldcore.component_registry import list_pinned_components
from worldcore.agents import AgentFleet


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
        self.agent_fleet = AgentFleet(max_concurrency=4)
        current = kernel.registry.get(self.module_id)
        if current is None:
            current = kernel.register_module(self.module_id, self.version)
        if current.state is not ModuleState.ENABLED:
            kernel.enable_module(self.module_id)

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
            "agent_fleet": self.agent_fleet.status(),
            "agent_count": len(self.agent_fleet.status()["agents"]),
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

    def register_plugin(self, manifest):
        """Register a plugin through its manifest-aware engine and persist it."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is None:
            raise RuntimeError("Plugin Engine is not bound to OMEGA")
        registered = plugin_engine.register(manifest)
        self.kernel.store.save_plugin_manifest(
            registered.plugin_id, registered.version, registered.description, registered.permissions
        )
        entry = self.kernel.registry.get(registered.plugin_id)
        if entry is not None:
            self.kernel.store.save_module(
                entry.module_id, entry.version, entry.state.value, entry.dependencies
            )
        self.kernel.record_event("kernel.plugin.registered", {"plugin_id": registered.plugin_id}, actor_id="omega")
        return registered

    def unregister_module(self, module_id: str):
        """Remove a module through its domain lifecycle manager."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            entry = self.kernel.registry.get(module_id)
            plugin_engine.unregister(module_id)
            self.kernel.store.delete_plugin_manifest(module_id)
            self.kernel.store.delete_module(module_id)
            self.kernel.record_event("kernel.plugin.unregistered", {"plugin_id": module_id})
            return entry
        return self.kernel.unregister_module(module_id)

    def enable_module(self, module_id: str):
        """Enable a registered module under OMEGA's supervisory authority."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            entry = plugin_engine.enable(module_id)
            self.kernel.store.save_module(
                entry.module_id, entry.version, entry.state.value, entry.dependencies
            )
            self.kernel.record_event("kernel.plugin.enabled", {"plugin_id": module_id}, actor_id="omega")
            return entry
        return self.kernel.enable_module(module_id)

    def disable_module(self, module_id: str):
        """Disable a registered module under OMEGA's supervisory authority."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            entry = plugin_engine.disable(module_id)
            self.kernel.store.save_module(
                entry.module_id, entry.version, entry.state.value, entry.dependencies
            )
            self.kernel.record_event("kernel.plugin.disabled", {"plugin_id": module_id}, actor_id="omega")
            return entry
        return self.kernel.disable_module(module_id)

    def grant_capability(self, module_id: str, capability: str) -> bool:
        """Grant a module capability through the central policy authority."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = not self.kernel.policy.is_allowed(module_id, capability)
            plugin_engine.grant_permission(module_id, capability)
            if changed:
                self.kernel.store.save_grant(module_id, capability)
                self.kernel.record_event(
                    "kernel.capability.granted",
                    {"module_id": module_id, "capability": capability},
                    actor_id="omega",
                )
            return changed
        return self.kernel.grant_capability(module_id, capability)

    def revoke_capability(self, module_id: str, capability: str) -> bool:
        """Revoke a module capability through the central policy authority."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = plugin_engine.revoke_permission(module_id, capability)
            if changed:
                self.kernel.store.delete_grant(module_id, capability)
                self.kernel.record_event(
                    "kernel.capability.revoked",
                    {"module_id": module_id, "capability": capability},
                    actor_id="omega",
                )
            return changed
        return self.kernel.revoke_capability(module_id, capability)

    def _require_authority(self) -> None:
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

    def _reject_self_control(self, module_id: str) -> None:
        if module_id == self.module_id:
            raise ValueError("OMEGA cannot disable or reconfigure its own control authority")
