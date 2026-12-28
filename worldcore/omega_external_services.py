"""Explicit local service components for the remaining OMEGA adapters.

Remote integrations and identity assertions fail closed until a provider is
cryptographically configured. This module does not perform arbitrary execution.
"""
from __future__ import annotations

from typing import Any

from worldcore.omega_service_bindings import WorkflowService, ReleaseService
from worldcore.plugins import PluginEngine, PluginManifest


class FunctionRegistryService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.extensions: dict[str, dict[str, Any]] = {}

    def register_function(self, module_id: str, version: str,
                          dependencies: list[str] | None = None) -> dict[str, Any]:
        if not module_id.strip() or not version.strip():
            raise ValueError("module_id and version are required")
        item = self.omega.register_module(module_id, version, tuple(dependencies or ()))
        self.omega.kernel.record_event("omega.function_registry.function_registered",
            {"module_id": module_id, "version": version, "dependencies": dependencies or []},
            actor_id="omega")
        return {"module_id": item.module_id, "version": item.version, "state": item.state.value}

    def register_subfunction(self, function_id: str, parent_function_id: str,
                             name: str, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        if not all(isinstance(x, str) and x.strip()
                   for x in (function_id, parent_function_id, name)):
            raise ValueError("function_id, parent_function_id and name are required")
        valid_parent = parent_function_id == self.omega.function_registry.parent["function_id"]
        valid_parent = valid_parent or (
            self.omega.function_registry.get_subfunction(parent_function_id) is not None
        )
        if not valid_parent:
            raise ValueError("parent function is not registered")
        if function_id in self.extensions or self.omega.function_registry.get_subfunction(
            function_id
        ):
            raise ValueError("function_id already exists")
        item = {"function_id": function_id, "parent_function_id": parent_function_id,
                "name": name, "metadata": dict(metadata or {}), "status": "registered"}
        self.omega.kernel.record_event("omega.function_registry.subfunction_registered",
                                       item, actor_id="omega")
        self.extensions[function_id] = item
        return dict(item)

    def check_compatibility(self, module_id: str,
                            dependencies: list[str] | None = None) -> dict[str, Any]:
        missing = [dep for dep in (dependencies or [])
                   if self.omega.kernel.registry.get(dep) is None]
        return {"module_id": module_id, "compatible": not missing,
                "missing_dependencies": missing}


class IdentityService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def verify_identity(self, subject: str, issuer: str,
                        claims: dict[str, Any] | None = None) -> dict[str, Any]:
        if not subject.strip() or not issuer.strip():
            raise ValueError("subject and issuer are required")
        result = {"subject": subject, "issuer": issuer, "verified": False,
                  "status": "verification_provider_required",
                  "reason": "No cryptographic issuer verifier is configured.",
                  "claim_names": sorted((claims or {}).keys())}
        self.omega.kernel.record_event("omega.identity.verification_requested",
                                       result, actor_id="omega")
        return result


class ServiceGateway:
    ALLOWLIST = {
        "monitoring_service": {"measure_performance", "measure_resources", "classify_error"},
        "quality_service": {"run_quality_check"},
        "message_bus": {"publish_module_message"},
        "event_bus": {"process_event"},
        "knowledge_store": {"search", "detect_conflicts", "verify_information"},
    }

    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def call_service(self, service_key: str, operation: str,
                     payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if operation not in self.ALLOWLIST.get(service_key, set()):
            raise PermissionError("Service operation is not allowlisted")
        service = self.omega._services.get(service_key)
        method = getattr(service, operation, None) if service is not None else None
        if not callable(method):
            return {"status": "service_unavailable", "executed": False}
        return {"status": "completed", "executed": True,
                "result": method(**(payload or {}))}


class ApiGateway:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def handle_request(self, method: str, path: str,
                       payload: dict[str, Any] | None = None) -> dict[str, Any]:
        routes = {
            ("GET", "/health"): self.omega.kernel.health.report,
            ("GET", "/status"): self.omega.status,
            ("GET", "/functions"): self.omega.list_functions,
            ("GET", "/capabilities"): self.omega.list_subfunction_capabilities,
        }
        handler = routes.get((method.upper(), path)) if isinstance(method, str) else None
        if handler is None:
            return {"status": "rejected", "http_status": 404, "reason": "Route not registered"}
        return {"status": "completed", "http_status": 200, "data": handler()}


class PluginEngineService:
    """OMEGA-facing adapter over the declarative, non-executing PluginEngine."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.engine = PluginEngine(omega.kernel.registry, omega.kernel.policy)
        # Kernel restores plugin manifests before OMEGA builds its service bindings.
        # Rehydrate the engine's in-memory manifest index to keep lifecycle routing
        # and permission checks consistent after process restart.
        for saved in omega.kernel.store.list_plugin_manifests():
            self.engine.restore_manifest(PluginManifest(
                plugin_id=saved["plugin_id"],
                version=saved["version"],
                description=saved.get("description", ""),
                permissions=tuple(saved.get("permissions", ())),
            ))

    def register(self, manifest: PluginManifest) -> PluginManifest:
        return self.engine.register(manifest)

    def restore_manifest(self, manifest: PluginManifest) -> PluginManifest:
        return self.engine.restore_manifest(manifest)

    def get(self, plugin_id: str) -> dict[str, object] | None:
        return self.engine.get(plugin_id)

    def list_plugins(self) -> list[dict[str, object]]:
        return self.engine.list_plugins()

    def enable(self, plugin_id: str):
        return self.engine.enable(plugin_id)

    def disable(self, plugin_id: str):
        return self.engine.disable(plugin_id)

    def grant_permission(self, plugin_id: str, permission: str) -> None:
        self.engine.grant_permission(plugin_id, permission)

    def revoke_permission(self, plugin_id: str, permission: str) -> bool:
        return self.engine.revoke_permission(plugin_id, permission)

    def require_permission(self, plugin_id: str, permission: str) -> None:
        self.engine.require_permission(plugin_id, permission)

    def unregister(self, plugin_id: str) -> PluginManifest:
        return self.engine.unregister(plugin_id)

    def manage_plugin(self, action: str, plugin_id: str | None = None) -> dict[str, Any]:
        if action == "list":
            return {"plugins": self.list_plugins()}
        if not plugin_id:
            raise ValueError("plugin_id is required")
        if action == "get":
            item = self.get(plugin_id)
        elif action == "enable":
            item = self.enable(plugin_id)
        elif action == "disable":
            item = self.disable(plugin_id)
        else:
            raise ValueError("action must be list, get, enable or disable")
        if item is None:
            raise KeyError("Plugin not found")
        if isinstance(item, dict):
            return item
        return {"plugin_id": item.module_id, "version": item.version,
                "state": item.state.value}

class IntegrationGateway:
    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.connectors: dict[str, dict[str, Any]] = {}
        self.interfaces: dict[str, dict[str, Any]] = {}
        self.flows: list[dict[str, Any]] = []

    def connect_service(self, connector_id: str, provider: str,
                        capabilities: list[str] | None = None,
                        endpoint: str | None = None) -> dict[str, Any]:
        if not connector_id.strip() or not provider.strip():
            raise ValueError("connector_id and provider are required")
        if connector_id in self.connectors:
            raise ValueError("connector already exists")
        item = {"connector_id": connector_id, "provider": provider,
                "capabilities": list(capabilities or []), "endpoint_configured": bool(endpoint),
                "status": "configured_not_connected", "remote_calls_enabled": False}
        self.connectors[connector_id] = item
        self.omega.kernel.record_event(
            "omega.integration.connector_configured", item, actor_id="omega"
        )
        return dict(item)

    def inspect_connector(self, connector_id: str) -> dict[str, Any]:
        if connector_id not in self.connectors:
            raise KeyError("Connector not found")
        return dict(self.connectors[connector_id])

    def manage_interface(self, interface_id: str, connector_id: str,
                         schema: dict[str, Any], action: str = "register") -> dict[str, Any]:
        if action == "remove":
            if interface_id not in self.interfaces:
                raise KeyError("Interface not found")
            del self.interfaces[interface_id]
            return {"interface_id": interface_id, "removed": True}
        if action != "register" or connector_id not in self.connectors:
            raise ValueError("register requires an existing connector")
        if not isinstance(schema, dict) or not schema:
            raise ValueError("schema must be a non-empty object")
        item = {"interface_id": interface_id, "connector_id": connector_id,
                "schema": dict(schema), "status": "registered"}
        self.interfaces[interface_id] = item
        return dict(item)

    def inspect_data_flow(self, connector_id: str | None = None) -> dict[str, Any]:
        items = [x for x in self.flows if connector_id is None or x["connector_id"] == connector_id]
        return {"flows": items, "count": len(items), "remote_data_transfer": False}

    def synchronize(self, connector_id: str) -> dict[str, Any]:
        if connector_id not in self.connectors:
            raise KeyError("Connector not found")
        result = {"connector_id": connector_id, "status": "blocked_not_connected",
                  "synchronized": False,
                  "reason": "Provider-specific authenticated connector is not installed."}
        self.flows.append({"connector_id": connector_id, "status": result["status"]})
        self.omega.kernel.record_event("omega.integration.synchronization_blocked",
                                       result, actor_id="omega")
        return result


class TestService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def inspect_test_results(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(results, list):
            raise ValueError("results must be a list")
        allowed = {"passed", "failed", "skipped", "error"}
        if any(not isinstance(x, dict) or x.get("status") not in allowed for x in results):
            raise ValueError("Each test result needs a recognized status")
        counts = {key: sum(x["status"] == key for x in results) for key in sorted(allowed)}
        return {"source": "provided_test_results", "executed_by_omega": False,
                "total": len(results), "counts": counts,
                "all_passed": bool(results) and counts["failed"] == 0 and counts["error"] == 0}


class ExtendedWorkflowService(WorkflowService):
    def dispatch_approved(self, workflow_id: str, approved_by: str) -> dict[str, Any]:
        if not approved_by.strip():
            raise ValueError("approved_by is required")
        workflow = self.omega.approve_agent_workflow(workflow_id, approved_by)
        event = self.omega.kernel.record_event(
            "omega.workflow.dispatch_requested",
            {"workflow_id": workflow_id, "approved_by": approved_by,
             "worker_dispatch": "awaiting_async_worker"}, actor_id=approved_by)
        return {"workflow": workflow, "approved": True, "dispatch_started": False,
                "worker_dispatch_required": True, "event": event}


class ExtendedReleaseService(ReleaseService):
    def coordinate_updates(self, version: str, change_summary: str,
                           approved_by: str | None = None) -> dict[str, Any]:
        if not version.strip() or not change_summary.strip():
            raise ValueError("version and change_summary are required")
        event = self.omega.kernel.record_event(
            "omega.release.update_plan_recorded",
            {"version": version, "change_summary": change_summary,
             "approved_by": approved_by, "deployment_started": False},
            actor_id=approved_by or "omega")
        return {"version": version, "status": "planned",
                "deployment_started": False, "event": event}
