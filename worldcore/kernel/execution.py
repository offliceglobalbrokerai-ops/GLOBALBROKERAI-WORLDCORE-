"""Fail-closed execution gateway joining kernel authorization, quotas and sandbox.

This gateway never executes plugin code in-process. Tenant quotas are isolated
by tenant and module; authentication and membership must be checked by the
calling API before invoking this internal gateway.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxResult,
    SandboxUnavailableError,
)


@dataclass(frozen=True)
class ExecutionRequest:
    tenant_id: str
    module_id: str
    plugin_id: str
    version: str
    permission: str
    package_root: str
    entrypoint: str
    payload: dict[str, object]
    tenant_permission: str | None = None
    cpu_units: int = 1
    memory_mb: int = 64


class KernelExecutionGateway:
    """Authorize, account and delegate a single isolated module invocation."""

    def __init__(
        self, kernel: Any, supervisor: PluginProcessSupervisor, *,
        runtime_policy: Any | None = None,
    ) -> None:
        self.kernel = kernel
        self.supervisor = supervisor
        self.runtime_policy = runtime_policy

    def cancel(self, execution_id: str) -> bool:
        """Internal process-control operation; caller must authorize tenant ownership."""
        return self.supervisor.cancel(execution_id)

    def execute(
        self, request: ExecutionRequest, *, execution_id: str | None = None
    ) -> SandboxResult:
        if execution_id is not None and (
            not isinstance(execution_id, str)
            or not execution_id.strip()
            or len(execution_id) > 128
        ):
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        if (
            not isinstance(request.tenant_id, str) or not request.tenant_id.strip()
            or request.tenant_id != request.tenant_id.strip() or len(request.tenant_id) > 128
        ):
            raise ValueError("tenant_id must be a non-empty string of at most 128 characters")
        for field_name in (
            "module_id", "plugin_id", "version", "permission", "package_root", "entrypoint"
        ):
            value = getattr(request, field_name)
            if not isinstance(value, str) or not value.strip() or len(value) > 1024:
                raise ValueError(
                    f"{field_name} must be a non-empty string of at most 1024 characters"
                )
        for field_name in ("cpu_units", "memory_mb"):
            value = getattr(request, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{field_name} must be a positive integer")
        if not isinstance(request.payload, dict):
            raise ValueError("execution payload must be a JSON object")
        try:
            json.dumps(request.payload, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("execution payload must contain finite JSON values only") from exc
        if not self.supervisor.enabled:
            raise SandboxUnavailableError(
                "execution denied: no independently reviewed external sandbox is configured"
            )

        if self.runtime_policy is not None and (
            not isinstance(request.tenant_permission, str) or not request.tenant_permission.strip()
        ):
            raise PermissionError("tenant plugin permission is required for runtime authorization")

        # Apply the launcher's exact wire-size limit before reserving tenant
        # resources. The sandbox repeats this check at the process boundary;
        # this early check prevents oversized requests from entering admission.
        scoped_payload = {
            "tenant_id": request.tenant_id,
            "module_id": request.module_id,
            "input": request.payload,
        }
        wire_request = {
            "protocol": "worldcore.plugin.v1",
            "plugin_id": request.plugin_id,
            "version": request.version,
            "entrypoint": str(Path(request.entrypoint)),
            "payload": scoped_payload,
        }
        encoded_request = json.dumps(
            wire_request, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        max_input_bytes = getattr(self.supervisor, "max_input_bytes", None)
        if isinstance(max_input_bytes, int) and len(encoded_request) > max_input_bytes:
            raise ValueError("execution request exceeds configured sandbox input limit")

        self.kernel.require_capability(request.module_id, request.permission)
        reservation = self.kernel.resources.reserve(
            request.module_id,
            tenant_id=request.tenant_id,
            cpu_units=request.cpu_units,
            memory_mb=request.memory_mb,
        )
        try:
            # Revalidate tenant grant, installation health and package integrity
            # after admission, immediately before crossing the process boundary.
            package_root = Path(request.package_root)
            entrypoint = request.entrypoint
            if self.runtime_policy is not None:
                package_root, entrypoint = self.runtime_policy.prepare_execution(
                    tenant_id=request.tenant_id,
                    plugin_id=request.plugin_id,
                    version=request.version,
                    permission=request.tenant_permission,
                    package_root=request.package_root,
                    entrypoint=request.entrypoint,
                )
            return self.supervisor.execute(
                plugin_id=request.plugin_id,
                version=request.version,
                package_root=package_root,
                entrypoint=entrypoint,
                payload=scoped_payload,
                execution_id=execution_id,
            )
        finally:
            self.kernel.resources.release(reservation.reservation_id)
