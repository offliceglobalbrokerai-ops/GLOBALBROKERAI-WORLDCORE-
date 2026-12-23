"""Tenant-aware fail-closed authorization gate for installed plugin packages.

This gate checks organization declaration, explicit tenant grant, installed
package version and package health before delegating to an operator-configured
external sandbox launcher. It does not itself provide OS isolation.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Protocol

from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxResult,
    SandboxUnavailableError,
)


class TenantMetadataStore(Protocol):
    def get(self, tenant_id: str, plugin_id: str) -> dict[str, Any] | None: ...


class TenantPackageStore(Protocol):
    def list_versions(self, tenant_id: str, plugin_id: str) -> list[dict[str, Any]]: ...
    def health(self, tenant_id: str, plugin_id: str, version: str) -> dict[str, object]: ...


@dataclass(frozen=True)
class TenantPluginAuthorization:
    tenant_id: str
    plugin_id: str
    version: str
    permission: str


class TenantPluginRuntimePolicy:
    """Fail-closed tenant authorization immediately before sandbox execution."""

    def __init__(
        self,
        metadata_store: TenantMetadataStore,
        package_store: TenantPackageStore,
        supervisor: PluginProcessSupervisor,
    ) -> None:
        self.metadata_store = metadata_store
        self.package_store = package_store
        self.supervisor = supervisor

    def authorize(
        self, *, tenant_id: str, plugin_id: str, version: str, permission: str
    ) -> TenantPluginAuthorization:
        if not all(isinstance(value, str) and value.strip() for value in (
            tenant_id, plugin_id, version, permission
        )):
            raise ValueError("tenant, plugin, version and permission are required")

        declaration = self.metadata_store.get(tenant_id, plugin_id)
        if declaration is None:
            raise PermissionError("plugin is not declared for this organization")

        declared = declaration.get("permissions", [])
        granted = declaration.get("granted_permissions", [])
        if permission not in declared:
            raise PermissionError("permission is not declared by this organization's plugin")
        if permission not in granted:
            raise PermissionError("permission has not been granted by this organization")

        installed = self.package_store.list_versions(tenant_id, plugin_id)
        if not any(item.get("version") == version for item in installed):
            raise PermissionError("requested plugin version is not installed for this organization")

        health = self.package_store.health(tenant_id, plugin_id, version)
        if health.get("healthy") is not True:
            raise PermissionError("plugin package health check failed")

        runtime_verifier = getattr(self.package_store, "verify_for_runtime", None)
        if not callable(runtime_verifier):
            raise PermissionError("runtime denied: package store does not support integrity verification")
        verification = runtime_verifier(tenant_id, plugin_id, version)
        if not isinstance(verification, dict) or verification.get("verified") is not True:
            raise PermissionError("runtime denied: package integrity verification did not succeed")

        if not self.supervisor.enabled:
            raise SandboxUnavailableError(
                "plugin execution denied: configure and independently review an OS sandbox launcher"
            )

        return TenantPluginAuthorization(tenant_id, plugin_id, version, permission)

    def execute(
        self,
        *,
        tenant_id: str,
        plugin_id: str,
        version: str,
        permission: str,
        package_root: str,
        entrypoint: str,
        payload: dict[str, object],
    ) -> SandboxResult:
        self.authorize(
            tenant_id=tenant_id,
            plugin_id=plugin_id,
            version=version,
            permission=permission,
        )
        if not isinstance(payload, dict):
            raise ValueError("plugin payload must be a JSON object")
        # Tenant context is explicit in the process protocol; the external
        # sandbox remains responsible for enforcing filesystem/network limits.
        scoped_payload: dict[str, object] = {
            "tenant_id": tenant_id,
            "input": payload,
        }
        return self.supervisor.execute(
            plugin_id=plugin_id,
            version=version,
            package_root=package_root,
            entrypoint=entrypoint,
            payload=scoped_payload,
        )


class TenantPluginKernelGateway:
    """Preserve tenant package authorization while routing work through the kernel."""

    def __init__(
        self,
        runtime_policy: TenantPluginRuntimePolicy,
        kernel_gateway: KernelExecutionGateway,
    ) -> None:
        self.runtime_policy = runtime_policy
        self.kernel_gateway = kernel_gateway

    @property
    def enabled(self) -> bool:
        return self.kernel_gateway.supervisor.enabled

    def execute(
        self, request: ExecutionRequest, *, execution_id: str | None = None
    ) -> SandboxResult:
        if not isinstance(request, ExecutionRequest):
            raise TypeError("request must be an ExecutionRequest")
        if not isinstance(request.payload, dict):
            raise ValueError("tenant plugin execution payload must be an object")
        permission = request.payload.get("tenant_plugin_permission")
        plugin_input = request.payload.get("input")
        if not isinstance(permission, str) or not permission.strip():
            raise ValueError("tenant plugin permission is required")
        if not isinstance(plugin_input, dict):
            raise ValueError("tenant plugin input must be an object")

        # Re-check tenant grant, installed version, health and package integrity
        # immediately before the kernel gateway reserves resources and launches.
        self.runtime_policy.authorize(
            tenant_id=request.tenant_id,
            plugin_id=request.plugin_id,
            version=request.version,
            permission=permission,
        )
        return self.kernel_gateway.execute(
            replace(request, payload=plugin_input), execution_id=execution_id
        )

    def cancel(self, execution_id: str) -> bool:
        return self.kernel_gateway.cancel(execution_id)
