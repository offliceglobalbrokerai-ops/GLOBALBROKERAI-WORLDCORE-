"""Fail-closed execution gateway joining kernel authorization, quotas and sandbox.

This gateway never executes plugin code in-process. It delegates only to the
operator-configured external sandbox process supervisor.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from worldcore.kernel.policy import CentralPolicyDecisionService, PolicyRequest
from worldcore.plugins.sandbox import (
    PluginProcessSupervisor,
    SandboxResult,
    SandboxUnavailableError,
)


_TENANT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PRINCIPAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,159}$")


def validate_execution_identity(tenant_id: str, principal_id: str | None) -> None:
    """Validate bounded identity selectors before any filesystem or policy side effect.

    This checks syntax only. Authentication and tenant membership must be
    established by the host service; caller-supplied IDs are not credentials.
    """
    if not isinstance(tenant_id, str) or not _TENANT_ID.fullmatch(tenant_id):
        raise ValueError("tenant_id must be a canonical ASCII identifier")
    if principal_id is not None and (
        not isinstance(principal_id, str) or not _PRINCIPAL_ID.fullmatch(principal_id)
    ):
        raise ValueError("principal_id must be a canonical ASCII identifier")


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
    cpu_units: int = 1
    memory_mb: int = 64
    principal_id: str | None = None


class KernelExecutionGateway:
    """Authorize, account and delegate a single isolated module invocation."""

    def __init__(
        self, kernel: Any, supervisor: PluginProcessSupervisor,
        audit_store: Any | None = None,
        policy_service: CentralPolicyDecisionService | None = None,
        max_payload_bytes: int = 1_048_576,
    ) -> None:
        if isinstance(max_payload_bytes, bool) or not isinstance(max_payload_bytes, int) or max_payload_bytes <= 0:
            raise ValueError("max_payload_bytes must be a positive integer")
        self.max_payload_bytes = max_payload_bytes
        self.kernel = kernel
        self.supervisor = supervisor
        self.audit_store = audit_store
        self.policy_service = policy_service

    def _audit(
        self, request: ExecutionRequest, execution_id: str | None,
        outcome: str, reason_code: str,
    ) -> None:
        if self.audit_store is None:
            return
        self.audit_store.record(
            actor_id=request.principal_id or "system.unattributed",
            tenant_id=request.tenant_id,
            module_id=request.module_id,
            plugin_id=request.plugin_id,
            action=request.permission,
            outcome=outcome,
            reason_code=reason_code,
            execution_id=execution_id,
        )

    def cancel(self, execution_id: str) -> bool:
        """Latch cancellation even when the external process has not started yet."""
        cancel_pending = getattr(self.supervisor, "cancel_pending", None)
        if callable(cancel_pending):
            return bool(cancel_pending(execution_id))
        return self.supervisor.cancel(execution_id)

    def clear_cancelled(self, execution_id: str) -> None:
        clear = getattr(self.supervisor, "clear_cancelled", None)
        if callable(clear):
            clear(execution_id)

    def execute(self, request: ExecutionRequest, *, execution_id: str | None = None) -> SandboxResult:
        if execution_id is not None and (
            not isinstance(execution_id, str)
            or not execution_id.strip()
            or len(execution_id) > 128
        ):
            raise ValueError("execution_id must be a non-empty string of at most 128 characters")
        validate_execution_identity(request.tenant_id, request.principal_id)
        for field_name in ("module_id", "plugin_id", "version", "permission", "package_root", "entrypoint"):
            value = getattr(request, field_name)
            if not isinstance(value, str) or not value.strip() or len(value) > 1024:
                raise ValueError(f"{field_name} must be a non-empty string of at most 1024 characters")
        for field_name in ("cpu_units", "memory_mb"):
            value = getattr(request, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{field_name} must be a positive integer")
        if not isinstance(request.payload, dict):
            raise ValueError("execution payload must be a JSON object")
        try:
            # Serialize once, with the same UTF-8 representation used by the process
            # protocol, and reject oversized input before policy/audit/quota side effects.
            encoded_payload = json.dumps(
                request.payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise ValueError("execution payload must contain valid finite UTF-8 JSON values") from exc
        if len(encoded_payload) > self.max_payload_bytes:
            raise ValueError("execution payload exceeds the configured byte limit")
        # Resolve and validate package paths before writing an allow audit record
        # or reserving resources. The launcher repeats these checks at the OS boundary.
        try:
            package_root = Path(request.package_root).resolve(strict=True)
            relative_entrypoint = Path(request.entrypoint)
            if (
                not package_root.is_dir()
                or relative_entrypoint.is_absolute()
                or not relative_entrypoint.parts
                or any(part in {"", ".", ".."} for part in relative_entrypoint.parts)
            ):
                raise ValueError("invalid plugin package root or entrypoint")
            entrypoint_path = (package_root / relative_entrypoint).resolve(strict=True)
            if not entrypoint_path.is_file() or not entrypoint_path.is_relative_to(package_root):
                raise ValueError("plugin entrypoint must resolve to a file inside package_root")
        except (OSError, RuntimeError) as exc:
            raise ValueError("plugin package root or entrypoint is unavailable") from exc
        # Capability policy is deny-by-default and requires an enabled module.
        # Tenant-scoped grants are mandatory. Legacy module-wide grants never
        # authorize cross-tenant execution.
        require_tenant_capability = getattr(self.kernel, "require_tenant_capability", None)
        if not callable(require_tenant_capability):
            raise PermissionError("tenant-scoped capability policy is unavailable")
        try:
            require_tenant_capability(
                request.tenant_id, request.module_id, request.permission
            )
        except Exception:
            try:
                self._audit(request, execution_id, "deny", "tenant_capability_denied")
            except Exception:
                # The original authorization failure already denies execution.
                pass
            raise
        # Once central policy rules are activated, every kernel execution must
        # also satisfy an exact principal/module/action/tenant policy decision.
        if self.policy_service is not None and self.policy_service.is_configured:
            if not request.principal_id:
                try:
                    self._audit(request, execution_id, "deny", "authenticated_principal_missing")
                except Exception:
                    pass
                raise PermissionError("execution denied: authenticated principal is required")
            try:
                self.policy_service.require(PolicyRequest(
                    principal_id=request.principal_id,
                    action=request.permission,
                    resource_type="plugin",
                    resource_id=request.plugin_id,
                    module_id=request.module_id,
                    tenant_id=request.tenant_id,
                ))
            except Exception as exc:
                try:
                    self._audit(request, execution_id, "deny", "central_policy_denied")
                except Exception:
                    pass
                raise PermissionError("execution denied by central policy") from exc
        if not self.supervisor.enabled:
            try:
                self._audit(request, execution_id, "deny", "sandbox_unavailable")
            except Exception:
                pass
            raise SandboxUnavailableError(
                "execution denied: no independently reviewed external sandbox is configured"
            )
        # The allow record must be durable before any resource reservation or
        # sandbox side effect. Audit unavailability therefore fails closed.
        try:
            self._audit(request, execution_id, "allow", "tenant_and_central_policy_granted")
        except Exception as exc:
            raise PermissionError("execution denied: security audit is unavailable") from exc
        # A module must have explicit quotas before it can request execution.
        reservation = self.kernel.resources.reserve(
            request.module_id,
            cpu_units=request.cpu_units,
            memory_mb=request.memory_mb,
            tenant_id=request.tenant_id,
        )
        try:
            scoped_payload = {
                "tenant_id": request.tenant_id,
                "module_id": request.module_id,
                "input": request.payload,
            }
            return self.supervisor.execute(
                plugin_id=request.plugin_id,
                version=request.version,
                package_root=Path(request.package_root),
                entrypoint=request.entrypoint,
                payload=scoped_payload,
                execution_id=execution_id,
                memory_limit_mb=request.memory_mb,
            )
        finally:
            # Release accounting even if the launcher fails or times out.
            self.kernel.resources.release(reservation.reservation_id)
