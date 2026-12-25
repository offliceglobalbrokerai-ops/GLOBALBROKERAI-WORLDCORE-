"""Governed boundary between OMEGA and the AI Orchestrator runtime.

The bridge requires authenticated-principal authorization, a kernel capability
grant, and a durable idempotency claim before dispatching work.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from worldcore.platform_contracts import (
    ContractValidationError,
    ScopedModuleRequest,
)


PrincipalAuthorizer = Callable[[str, str, str | None, str], bool]
IdempotencyClaim = Callable[[str, str], bool]


class SQLiteIdempotencyClaimStore:
    """Atomic persistent idempotency claims, scoped by tenant and key."""

    def __init__(self, database_path: str) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._connection = sqlite3.connect(
            self.database_path, timeout=10, check_same_thread=False
        )
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS worldcore_platform_idempotency (
                tenant_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, idempotency_key)
            )
            """
        )
        self._connection.commit()

    def claim(self, tenant_id: str, idempotency_key: str) -> bool:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required for idempotency claim")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        with self._lock:
            cursor = self._connection.execute(
                """
                INSERT OR IGNORE INTO worldcore_platform_idempotency
                    (tenant_id, idempotency_key, created_at)
                VALUES (?, ?, ?)
                """,
                (tenant_id, idempotency_key, datetime.now(timezone.utc).isoformat()),
            )
            self._connection.commit()
            return cursor.rowcount == 1

    def close(self) -> None:
        with self._lock:
            self._connection.close()


class GovernedOrchestratorBridge:
    """Validate scope and OMEGA capability policy before dispatching AI work."""

    target_module_id = "worldcore.ai.orchestrator"
    contract_versions = ("1.0.0",)

    def __init__(
        self,
        omega_control_plane: Any,
        orchestrator_runtime: Any,
        principal_authorizer: PrincipalAuthorizer,
        idempotency_claim: IdempotencyClaim,
    ) -> None:
        if omega_control_plane is None or not hasattr(omega_control_plane, "kernel"):
            raise ValueError("an OMEGA control plane with a kernel is required")
        if orchestrator_runtime is None or not callable(
            getattr(orchestrator_runtime, "execute", None)
        ):
            raise ValueError("an executable AI Orchestrator runtime is required")
        if not callable(principal_authorizer):
            raise ValueError("principal_authorizer callback is required")
        if not callable(idempotency_claim):
            raise ValueError("idempotency_claim callback is required")
        self.omega = omega_control_plane
        self.runtime = orchestrator_runtime
        self.principal_authorizer = principal_authorizer
        self.idempotency_claim = idempotency_claim

    def _prepare_dispatch(
        self,
        request: ScopedModuleRequest,
        *,
        subfunction_id: str,
        action: str,
    ) -> dict[str, Any]:
        if not isinstance(request, ScopedModuleRequest):
            raise ContractValidationError("request must be a ScopedModuleRequest")
        request.validate(supported_contract_versions=self.contract_versions)
        if request.target_module_id != self.target_module_id:
            raise ContractValidationError("request target is not the AI Orchestrator")
        if request.tenant_id is None:
            raise ContractValidationError("tenant scope is required for AI Orchestrator dispatch")
        if not isinstance(action, str) or not action.strip() or action != request.operation:
            raise ContractValidationError("dispatch action must match the request operation")
        if not isinstance(subfunction_id, str) or not subfunction_id.strip():
            raise ContractValidationError("subfunction_id is required")
        if not isinstance(request.payload, Mapping):
            raise ContractValidationError("request payload must be an object")
        payload_tenant = request.payload.get("tenant_id")
        if payload_tenant is not None and payload_tenant != request.tenant_id:
            raise ContractValidationError("payload tenant scope does not match request scope")

        allowed = self.omega.kernel.policy.is_allowed(
            request.caller_module_id, request.capability
        )
        if allowed is not True:
            raise PermissionError("OMEGA kernel policy denied the requested capability")

        principal_allowed = self.principal_authorizer(
            request.principal_id,
            request.tenant_id,
            request.workspace_id,
            request.operation,
        )
        if principal_allowed is not True:
            raise PermissionError("principal is not authorized for this tenant operation")
        if request.idempotency_key is None:
            raise ContractValidationError("idempotency_key is required for orchestrator dispatch")
        if self.idempotency_claim(request.tenant_id, request.idempotency_key) is not True:
            raise PermissionError("idempotency key was already used or could not be claimed")

        # Commit a minimal audit event before dispatch. Prompt/payload contents are
        # deliberately excluded from the kernel audit record.
        self.omega.kernel.record_event(
            "platform.ai_orchestrator.dispatch.requested",
            {
                "request_id": request.request_id,
                "correlation_id": request.correlation_id,
                "principal_id": request.principal_id,
                "tenant_id": request.tenant_id,
                "caller_module_id": request.caller_module_id,
                "target_module_id": request.target_module_id,
                "operation": request.operation,
                "subfunction_id": subfunction_id,
            },
            actor_id=request.principal_id,
        )
        scoped_payload = dict(request.payload)
        scoped_payload["tenant_id"] = request.tenant_id
        return scoped_payload

    def dispatch(
        self,
        request: ScopedModuleRequest,
        *,
        subfunction_id: str,
        action: str,
    ) -> dict[str, Any]:
        scoped_payload = self._prepare_dispatch(
            request, subfunction_id=subfunction_id, action=action
        )
        result = self.runtime.execute(
            subfunction_id,
            action=action,
            payload=scoped_payload,
        )
        if not isinstance(result, dict):
            raise RuntimeError("AI Orchestrator returned a non-object result")
        return result

    async def dispatch_async(
        self,
        request: ScopedModuleRequest,
        *,
        subfunction_id: str,
        action: str,
    ) -> dict[str, Any]:
        execute_async = getattr(self.runtime, "execute_async", None)
        if not callable(execute_async):
            raise RuntimeError("AI Orchestrator async runtime is unavailable")
        scoped_payload = self._prepare_dispatch(
            request, subfunction_id=subfunction_id, action=action
        )
        result = await execute_async(
            subfunction_id,
            action=action,
            payload=scoped_payload,
        )
        if not isinstance(result, dict):
            raise RuntimeError("AI Orchestrator returned a non-object result")
        return result
