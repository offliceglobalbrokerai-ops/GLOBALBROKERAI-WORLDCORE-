"""Governed boundary between OMEGA and the AI Orchestrator runtime.

The bridge requires an authenticated-principal authorization callback and a
kernel capability grant. It never trusts a tenant ID supplied only in payload.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from worldcore.platform_contracts import (
    ContractValidationError,
    ScopedModuleRequest,
)


PrincipalAuthorizer = Callable[[str, str, str | None, str], bool]
IdempotencyClaim = Callable[[str, str], bool]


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

    def dispatch(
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
        result = self.runtime.execute(
            subfunction_id,
            action=action,
            payload=scoped_payload,
        )
        if not isinstance(result, dict):
            raise RuntimeError("AI Orchestrator returned a non-object result")
        return result
