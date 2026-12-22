"""Tenant-aware fail-closed authorization gate for installed plugin packages.

This gate checks organization declaration, explicit tenant grant, installed
package version and package health before delegating to an operator-configured
external sandbox launcher. It does not itself provide OS isolation.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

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

    def prepare_execution(
        self,
        *,
        tenant_id: str,
        plugin_id: str,
        version: str,
        permission: str,
        package_root: str,
        entrypoint: str,
    ) -> tuple[Path, str]:
        """Verify tenant authorization and return the canonical installed target."""
        self.authorize(
            tenant_id=tenant_id,
            plugin_id=plugin_id,
            version=version,
            permission=permission,
        )
        location_resolver = getattr(self.package_store, "runtime_location", None)
        if not callable(location_resolver):
            raise PermissionError("runtime denied: package store cannot bind execution to an installed tenant path")
        installed_root = Path(location_resolver(tenant_id, plugin_id, version)).resolve(strict=True)
        requested_root = Path(package_root).resolve(strict=True)
        if requested_root != installed_root or not requested_root.is_dir():
            raise PermissionError("runtime denied: requested package path does not match the tenant's installed package")
        relative_entrypoint = Path(entrypoint)
        if (relative_entrypoint.is_absolute() or not relative_entrypoint.parts
                or any(part in {"", ".", ".."} for part in relative_entrypoint.parts)):
            raise PermissionError("runtime denied: unsafe plugin entrypoint")
        resolved_entrypoint = (installed_root / relative_entrypoint).resolve(strict=True)
        if not resolved_entrypoint.is_file() or not resolved_entrypoint.is_relative_to(installed_root):
            raise PermissionError("runtime denied: entrypoint is outside the verified installed package")
        return installed_root, relative_entrypoint.as_posix()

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
        installed_root, relative_entrypoint = self.prepare_execution(
            tenant_id=tenant_id,
            plugin_id=plugin_id,
            version=version,
            permission=permission,
            package_root=package_root,
            entrypoint=entrypoint,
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
            package_root=str(installed_root),
            entrypoint=relative_entrypoint,
            payload=scoped_payload,
        )
