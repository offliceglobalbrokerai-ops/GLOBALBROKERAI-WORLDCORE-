"""Tenant-aware fail-closed authorization gate for installed plugin packages.

This gate checks organization declaration, explicit tenant grant, installed
package version and package health before delegating to an operator-configured
external sandbox launcher. It does not itself provide OS isolation.
"""
from __future__ import annotations

import os
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import uuid4

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxResult,
    SandboxUnavailableError,
    linux_process_identity,
)


class TenantMetadataStore(Protocol):
    def get(self, tenant_id: str, plugin_id: str) -> dict[str, Any] | None: ...
    def revoke(
        self, tenant_id: str, plugin_id: str, permission: str, actor_id: str
    ) -> dict[str, Any]: ...
    def get_execution_generation(self, tenant_id: str, plugin_id: str) -> int: ...
    def execution_launch_guard(
        self, tenant_id: str, plugin_id: str, permission: str,
        expected_generation: int,
    ) -> AbstractContextManager[Any]: ...
    def is_execution_authorized(
        self, tenant_id: str, plugin_id: str, permission: str,
        expected_generation: int,
    ) -> bool: ...
    def register_execution(
        self, *, execution_id: str, tenant_id: str, plugin_id: str,
        pid: int, process_group: int, start_ticks: int, uid: int,
        owner_pid: int, owner_start_ticks: int, owner_uid: int,
        machine_id: str, boot_id: str, permission: str, generation: int,
        db: Any = None,
    ) -> None: ...
    def list_host_executions(self, machine_id: str) -> list[dict[str, Any]]: ...
    def remove_execution(self, execution_id: str) -> bool: ...


class TenantPackageStore(Protocol):
    def list_versions(self, tenant_id: str, plugin_id: str) -> list[dict[str, Any]]: ...
    def get_install_path(self, tenant_id: str, plugin_id: str, version: str) -> str: ...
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
        self.recovery_report: dict[str, int | str] = {
            "status": "unsupported", "terminated": 0, "stale": 0,
            "active": 0, "unresolved": 0,
        }
        current = linux_process_identity(os.getpid())
        if current is not None and all(
            hasattr(metadata_store, name)
            for name in ("list_host_executions", "remove_execution")
        ):
            records = metadata_store.list_host_executions(str(current["machine_id"]))
            self.recovery_report = supervisor.recover_orphaned_processes(
                records, metadata_store.remove_execution
            )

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

        if not isinstance(declaration, dict):
            raise PermissionError("plugin declaration is malformed")
        declared = declaration.get("permissions")
        granted = declaration.get("granted_permissions")
        if (
            not isinstance(declared, list)
            or not isinstance(granted, list)
            or any(not isinstance(item, str) or not item.strip() for item in declared)
            or any(not isinstance(item, str) or not item.strip() for item in granted)
        ):
            raise PermissionError("plugin permission metadata is malformed")
        if permission not in declared:
            raise PermissionError("permission is not declared by this organization's plugin")
        if permission not in granted:
            raise PermissionError("permission has not been granted by this organization")

        installed = self.package_store.list_versions(tenant_id, plugin_id)
        if not isinstance(installed, list) or any(
            not isinstance(item, dict)
            or not isinstance(item.get("version"), str)
            or not item["version"].strip()
            for item in installed
        ):
            raise PermissionError("installed plugin package metadata is malformed")
        if not any(item.get("version") == version for item in installed):
            raise PermissionError("requested plugin version is not installed for this organization")

        health = self.package_store.health(tenant_id, plugin_id, version)
        if not isinstance(health, dict) or health.get("healthy") is not True:
            raise PermissionError("plugin package health check failed")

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
        entrypoint: str,
        payload: dict[str, object],
    ) -> SandboxResult:
        # Read the durable epoch before authorization. A revoke committed by
        # another application process invalidates this snapshot as well.
        generation = self.metadata_store.get_execution_generation(tenant_id, plugin_id)
        local_generation = self.supervisor.execution_generation(tenant_id, plugin_id)
        self.authorize(
            tenant_id=tenant_id,
            plugin_id=plugin_id,
            version=version,
            permission=permission,
        )
        if not isinstance(payload, dict):
            raise ValueError("plugin payload must be a JSON object")
        # The package path is resolved from the authoritative tenant package
        # store; callers cannot substitute an arbitrary filesystem directory.
        package_root = self.package_store.get_install_path(tenant_id, plugin_id, version)
        if self.metadata_store.get_execution_generation(tenant_id, plugin_id) != generation:
            raise PermissionError(
                "plugin execution authorization was invalidated by a concurrent revoke"
            )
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
            tenant_id=tenant_id,
            expected_generation=local_generation,
            launch_guard=lambda: self.metadata_store.execution_launch_guard(
                tenant_id, plugin_id, permission, generation
            ),
            authorization_check=lambda: self.metadata_store.is_execution_authorized(
                tenant_id, plugin_id, permission, generation
            ),
            process_started=lambda process, db: self._register_process(
                process, tenant_id, plugin_id, permission, generation, db
            ),
            entrypoint=entrypoint,
            payload=scoped_payload,
        )

    def _register_process(
        self, process: Any, tenant_id: str, plugin_id: str,
        permission: str, generation: int, db: object,
    ):
        identity = linux_process_identity(process.pid)
        owner_identity = linux_process_identity(os.getpid())
        if identity is None or owner_identity is None:
            raise SandboxUnavailableError(
                "durable process recovery requires verified Linux /proc and machine identity"
            )
        execution_id = str(uuid4())
        self.metadata_store.register_execution(
            execution_id=execution_id,
            tenant_id=tenant_id,
            plugin_id=plugin_id,
            pid=int(identity["pid"]),
            process_group=int(identity["process_group"]),
            start_ticks=int(identity["start_ticks"]),
            uid=int(identity["uid"]),
            owner_pid=int(owner_identity["pid"]),
            owner_start_ticks=int(owner_identity["start_ticks"]),
            owner_uid=int(owner_identity["uid"]),
            machine_id=str(identity["machine_id"]),
            boot_id=str(identity["boot_id"]),
            permission=permission,
            generation=generation,
            db=db,
        )
        return lambda: self.metadata_store.remove_execution(execution_id)

    def terminate_plugin(self, *, tenant_id: str, plugin_id: str) -> int:
        """Terminate active executions for one tenant plugin and invalidate concurrent launches."""
        return self.supervisor.terminate_plugin(tenant_id, plugin_id)

    def revoke_permission(
        self, *, tenant_id: str, plugin_id: str, permission: str, actor_id: str
    ) -> dict[str, Any]:
        """Persist a permission revoke, then cancel active and in-flight plugin executions."""
        updated = self.metadata_store.revoke(tenant_id, plugin_id, permission, actor_id)
        # The durable epoch invalidates stale authorization snapshots in every
        # process sharing this SQLite database. Local termination additionally
        # stops processes owned by this supervisor instance.
        self.terminate_plugin(tenant_id=tenant_id, plugin_id=plugin_id)
        return updated

