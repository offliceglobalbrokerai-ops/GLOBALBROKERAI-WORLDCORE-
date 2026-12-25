"""Executable registry for the 500 AI Orchestrator central-coordination subfunctions.

All entries belong directly to the single main function. Operation routing is an
implementation detail, not a second-level function hierarchy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore
from worldcore.agents import list_agents


@dataclass(frozen=True)
class SubfunctionSpec:
    subfunction_id: str
    name: str
    operation: str


_OPERATION_RANGES = (
    (1, 50, "control"),
    (51, 100, "models"),
    (101, 150, "requests"),
    (151, 200, "processes"),
    (201, 250, "models"),
    (251, 300, "agents"),
    (301, 350, "tasks"),
    (351, 400, "tasks"),
    (401, 450, "workflows"),
    (451, 500, "monitoring"),
)


def _operation_for(sequence: int) -> str:
    for first, last, operation in _OPERATION_RANGES:
        if first <= sequence <= last:
            return operation
    raise ValueError(f"Invalid AI Orchestrator subfunction sequence: {sequence}")


def _build_catalog() -> tuple[SubfunctionSpec, ...]:
    return tuple(
        SubfunctionSpec(
            subfunction_id=f"001.{sequence:03d}",
            name=f"AI Orchestrator central coordination subfunction {sequence:03d}",
            operation=_operation_for(sequence),
        )
        for sequence in range(1, 501)
    )


SUBFUNCTIONS = _build_catalog()
SUBFUNCTION_BY_ID = {item.subfunction_id: item for item in SUBFUNCTIONS}


class UnknownSubfunction(KeyError):
    """Raised when a requested subfunction ID is not in the catalog."""


class UnsupportedSubfunctionOperation(ValueError):
    """Raised when an operation is not supported by the selected subfunction."""


class CentralCoordinationRuntime:
    """Routes registered IDs to the existing typed local-first runtime services.

    Registry membership does not imply that a subfunction has dedicated business
    logic. Unsupported domains are explicitly reported rather than simulated.
    """

    def __init__(self, orchestrator: AIOrchestrator, task_store: TaskStore, agent_fleet: Any | None = None, omega_control_plane: Any | None = None) -> None:
        self.orchestrator = orchestrator
        self.task_store = task_store
        self.agent_fleet = agent_fleet
        self.omega_control_plane = omega_control_plane

    def list_subfunctions(self, *, domain: str | None = None) -> list[dict[str, str]]:
        if domain not in (None, "central_ai_coordination"):
            return []
        return [
            {
                "id": item.subfunction_id,
                "name": item.name,
                "main_function": "001. AI Orchestrator – Central AI Coordination",
                "operation": item.operation,
                "runtime_status": self._runtime_status(item.operation),
            }
            for item in SUBFUNCTIONS
        ]

    def status(self) -> dict[str, Any]:
        connected = sum(
            self._runtime_status(item.operation) == "shared_runtime_connected"
            for item in SUBFUNCTIONS
        )
        return {
            "main_function": "001. AI Orchestrator – Central AI Coordination",
            "registered_subfunctions": len(SUBFUNCTIONS),
            "shared_runtime_connected_subfunctions": connected,
            "independently_implemented_subfunctions": 0,
            "not_yet_connected_to_dedicated_runtime": len(SUBFUNCTIONS) - connected,
            "providers": list(self.orchestrator.available_providers()),
        }

    def execute(
        self,
        subfunction_id: str,
        *,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        spec = SUBFUNCTION_BY_ID.get(subfunction_id)
        if spec is None:
            raise UnknownSubfunction(subfunction_id)
        data = payload or {}

        if action == "inspect":
            return {
                "id": spec.subfunction_id,
                "name": spec.name,
                "main_function": "001. AI Orchestrator – Central AI Coordination",
                "operation": spec.operation,
                "runtime_status": self._runtime_status(spec.operation),
            }

        if spec.operation == "control" and action == "status":
            return self.status()

        if spec.operation == "models" and action == "list":
            return {"providers": list(self.orchestrator.available_providers())}

        if spec.operation == "monitoring" and action == "status":
            if self.omega_control_plane is None:
                return {"available": False, "reason": "omega_control_plane_not_attached"}
            omega_status = self.omega_control_plane.status()
            fleet_status = omega_status.get("agent_fleet", {})
            coordination_status = omega_status.get("agent_coordination", {})
            return {
                "available": True,
                "read_only": True,
                "readiness": omega_status.get("readiness"),
                "production_ready": omega_status.get("production_ready", False),
                "module_count": omega_status.get("module_count", 0),
                "enabled_count": omega_status.get("enabled_count", 0),
                "agent_count": omega_status.get("agent_count", 0),
                "configured_agent_handlers": fleet_status.get("configured_handler_count", 0),
                "queued_agent_tasks": fleet_status.get("queued_count", 0),
                "running_agent_tasks": fleet_status.get("running_count", 0),
                "failed_agent_tasks": fleet_status.get("failed_count", 0),
                "workflow_count": coordination_status.get("workflow_count", 0),
                "workflow_status_counts": coordination_status.get("status_counts", {}),
            }

        if spec.operation == "monitoring" and action == "audit_integrity":
            if self.omega_control_plane is None:
                return {"available": False, "reason": "omega_control_plane_not_attached"}
            return self.omega_control_plane.audit_integrity()

        if spec.operation == "agents" and action == "list":
            definitions = list_agents()
            configured = {
                item["agent_id"]: self.agent_fleet.has_handler(item["agent_id"])
                for item in definitions
            } if self.agent_fleet is not None else {}
            return {
                "agents": [
                    {**item, "handler_configured": configured.get(item["agent_id"], False)}
                    for item in definitions
                ],
                "total": len(definitions),
            }

        if spec.operation == "agents" and action == "status":
            if self.agent_fleet is None:
                return {
                    "available": False,
                    "reason": "agent_fleet_not_attached",
                    "agent_count": len(list_agents()),
                    "configured_handler_count": 0,
                }
            fleet_status = self.agent_fleet.status()
            return {
                "available": True,
                "agent_count": fleet_status["agent_count"],
                "configured_handler_count": fleet_status["configured_handler_count"],
                "max_concurrency": fleet_status["max_concurrency"],
                "execution_mode": fleet_status["execution_mode"],
            }

        if spec.operation == "requests" and action == "validate":
            prompt = data.get("prompt")
            provider = data.get("provider")
            model = data.get("model")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if not isinstance(provider, str) or not provider.strip():
                raise ValueError("provider must be explicitly selected")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            return {
                "valid": True,
                "provider": provider,
                "model": model,
                "prompt_length": len(prompt),
            }

        if spec.operation == "models" and action == "generate":
            prompt = data.get("prompt")
            provider = data.get("provider")
            model = data.get("model")
            timeout = data.get("timeout", 60.0)
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if not isinstance(provider, str) or not provider.strip():
                raise ValueError("provider must be explicitly selected")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
                raise ValueError("timeout must be a positive number")
            result = self.orchestrator.generate(
                GenerationRequest(
                    prompt=prompt,
                    provider=provider,
                    model=model,
                    timeout=float(timeout),
                )
            )
            return {"text": result.text, "provider": result.provider, "model": result.model}

        if spec.operation == "tasks" and action == "create":
            prompt = data.get("prompt")
            provider = data.get("provider")
            model = data.get("model")
            tenant_id = data.get("tenant_id")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if not isinstance(provider, str) or not provider.strip():
                raise ValueError("provider must be explicitly selected")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            return self.task_store.create_task(
                prompt=prompt, provider=provider, model=model, tenant_id=tenant_id
            )

        if spec.operation == "tasks" and action == "list":
            limit = data.get("limit", 50)
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
                raise ValueError("limit must be an integer between 1 and 500")
            tenant_id = data.get("tenant_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            return {"tasks": self.task_store.list_tasks(limit=limit, tenant_id=tenant_id)}

        raise UnsupportedSubfunctionOperation(
            f"Action {action!r} is not available for {subfunction_id} ({spec.operation})"
        )

    def _runtime_status(self, operation: str) -> str:
        if operation in {"control", "models", "requests", "tasks"}:
            return "shared_runtime_connected"
        if operation == "agents" and self.agent_fleet is not None:
            return "shared_runtime_connected"
        if operation == "monitoring" and self.omega_control_plane is not None:
            return "shared_runtime_connected"
        return "registered_not_connected"
