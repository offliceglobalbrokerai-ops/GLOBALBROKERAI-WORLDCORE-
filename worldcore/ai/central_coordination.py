"""Executable registry for the 500 AI Orchestrator central-coordination subfunctions.

The registry is deliberately local-first. It exposes stable IDs and routes supported
operations through the existing AIOrchestrator and TaskStore; it never invents a
provider, silently falls back, or executes arbitrary code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore


@dataclass(frozen=True)
class SubfunctionSpec:
    subfunction_id: str
    name: str
    domain: str
    operation: str


_DOMAINS = (
    ("central_control", "Central AI control", "control"),
    ("model_coordination", "AI model coordination", "models"),
    ("request_management", "AI request management", "requests"),
    ("process_coordination", "AI process coordination", "processes"),
    ("model_collaboration", "Model collaboration", "models"),
    ("agent_coordination", "AI agent coordination", "agents"),
    ("task_distribution", "Task distribution", "tasks"),
    ("priority_dependencies", "Priority and dependency control", "tasks"),
    ("workflow_coordination", "Workflow coordination", "workflows"),
    ("monitoring_audit", "Monitoring and audit", "monitoring"),
)


def _build_catalog() -> tuple[SubfunctionSpec, ...]:
    items: list[SubfunctionSpec] = []
    for domain_index, (domain, label, operation) in enumerate(_DOMAINS):
        for offset in range(1, 51):
            sequence = domain_index * 50 + offset
            subfunction_id = f"001.{sequence:03d}"
            items.append(
                SubfunctionSpec(
                    subfunction_id=subfunction_id,
                    name=f"{label} operation {offset:02d}",
                    domain=domain,
                    operation=operation,
                )
            )
    return tuple(items)


SUBFUNCTIONS = _build_catalog()
SUBFUNCTION_BY_ID = {item.subfunction_id: item for item in SUBFUNCTIONS}


class UnknownSubfunction(KeyError):
    """Raised when a requested subfunction ID is not in the catalog."""


class UnsupportedSubfunctionOperation(ValueError):
    """Raised when an operation is not supported by the selected subfunction."""


class CentralCoordinationRuntime:
    """Connects all 500 stable subfunction IDs to shared, typed runtime services.

    The first release provides executable control, provider/model, request and task
    operations. Agent/workflow/monitoring domains are exposed in the registry and
    status response, but are not reported as operational until their dedicated
    runtimes are connected.
    """

    def __init__(self, orchestrator: AIOrchestrator, task_store: TaskStore) -> None:
        self.orchestrator = orchestrator
        self.task_store = task_store

    def list_subfunctions(self, *, domain: str | None = None) -> list[dict[str, str]]:
        items = SUBFUNCTIONS
        if domain is not None:
            items = tuple(item for item in items if item.domain == domain)
        return [
            {
                "id": item.subfunction_id,
                "name": item.name,
                "domain": item.domain,
                "operation": item.operation,
                "runtime_status": self._runtime_status(item.operation),
            }
            for item in items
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
            "domains": len(_DOMAINS),
        }

    def execute(self, subfunction_id: str, *, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        spec = SUBFUNCTION_BY_ID.get(subfunction_id)
        if spec is None:
            raise UnknownSubfunction(subfunction_id)
        data = payload or {}

        if action == "inspect":
            return {
                "id": spec.subfunction_id,
                "name": spec.name,
                "domain": spec.domain,
                "operation": spec.operation,
                "runtime_status": self._runtime_status(spec.operation),
            }

        if spec.operation == "control" and action == "status":
            return self.status()

        if spec.operation == "models" and action == "list":
            return {"providers": list(self.orchestrator.available_providers())}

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
            if not isinstance(prompt, str) or not isinstance(provider, str) or not isinstance(model, str):
                raise ValueError("prompt, provider and model are required strings")
            result = self.orchestrator.generate(
                GenerationRequest(prompt=prompt, provider=provider, model=model, timeout=float(timeout))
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
            if tenant_id is not None and not isinstance(tenant_id, str):
                raise ValueError("tenant_id must be a string when supplied")
            return self.task_store.create_task(
                prompt=prompt, provider=provider, model=model, tenant_id=tenant_id
            )

        if spec.operation == "tasks" and action == "list":
            limit = data.get("limit", 50)
            if not isinstance(limit, int) or not 1 <= limit <= 500:
                raise ValueError("limit must be an integer between 1 and 500")
            tenant_id = data.get("tenant_id")
            return {"tasks": self.task_store.list_tasks(limit=limit, tenant_id=tenant_id)}

        raise UnsupportedSubfunctionOperation(
            f"Action {action!r} is not available for {subfunction_id} ({spec.operation})"
        )

    @staticmethod
    def _runtime_status(operation: str) -> str:
        if operation in {"control", "models", "requests", "tasks"}:
            return "shared_runtime_connected"
        return "registered_not_connected"
