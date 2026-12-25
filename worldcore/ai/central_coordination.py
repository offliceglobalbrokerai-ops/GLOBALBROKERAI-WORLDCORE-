"""Executable registry for the 500 AI Orchestrator central-coordination subfunctions.

All entries belong directly to the single main function. Operation routing is an
implementation detail, not a second-level function hierarchy.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator, GenerationRequest
from worldcore.database import TaskStore
from worldcore.ai.coordination_evidence import CoordinationEvidenceStore
from worldcore.ai.central_coordination_catalog import CATALOG
from worldcore.agents import list_agents
from worldcore.ai.capability_runtime import CapabilityExecutionRuntime
from worldcore.ai_orchestrator_batch_registry import AIOrchestratorBatchRegistry


@dataclass(frozen=True)
class SubfunctionSpec:
    subfunction_id: str
    name: str
    group: str
    domain: str
    description: str
    capability_key: str
    capability_action: str
    operation: str


_GROUP_RANGES = (
    (1, 50, "Central AI Control"),
    (51, 100, "AI Systems Coordination"),
    (101, 150, "Request Management"),
    (151, 200, "Process Coordination"),
    (201, 250, "Model Collaboration Control"),
    (251, 300, "AI Agent Coordination"),
    (301, 350, "Central Task Distribution"),
    (351, 400, "Priority & Dependency Control"),
    (401, 450, "Workflow Coordination"),
    (451, 500, "Central Oversight & Control"),
)


def _group_for(sequence: int) -> str:
    for first, last, group in _GROUP_RANGES:
        if first <= sequence <= last:
            return group
    raise ValueError(f"Invalid AI Orchestrator subfunction sequence: {sequence}")


_OPERATION_RANGES = (
    (1, 50, "control"),
    (51, 100, "models"),
    (101, 150, "requests"),
    (151, 200, "processes"),
    (201, 250, "collaboration"),
    (251, 300, "agents"),
    (301, 350, "tasks"),
    (351, 400, "priority"),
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
            subfunction_id=f"001.{item.sequence:03d}",
            name=item.name,
            group=item.group,
            domain=item.domain,
            description=item.description,
            capability_key=item.capability_key,
            capability_action=item.capability_action,
            operation=item.handler_domain,
        )
        for item in CATALOG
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

    def __init__(
        self,
        orchestrator: AIOrchestrator,
        task_store: TaskStore,
        agent_fleet: Any | None = None,
        omega_control_plane: Any | None = None,
        task_worker: Any | None = None,
        evidence_store: CoordinationEvidenceStore | None = None,
    ) -> None:
        self.orchestrator = orchestrator
        self.task_store = task_store
        self.agent_fleet = agent_fleet
        self.omega_control_plane = omega_control_plane
        self.task_worker = task_worker
        self.evidence_store = evidence_store or CoordinationEvidenceStore(task_store.database_path)
        self.capability_runtime = CapabilityExecutionRuntime(
            database_path=task_store.database_path,
            orchestrator=orchestrator,
            task_store=task_store,
            evidence_store=self.evidence_store,
            agent_fleet=agent_fleet,
            omega_control_plane=omega_control_plane,
            task_worker=task_worker,
        )
        self.batch_registry = AIOrchestratorBatchRegistry()

    def list_subfunctions(self, *, domain: str | None = None) -> list[dict[str, str]]:
        if domain not in (None, "central_ai_coordination"):
            return []
        return [
            {
                "id": item.subfunction_id,
                "name": item.name,
                "group": item.group,
                "domain": item.domain,
                "description": item.description,
                "capability_key": item.capability_key,
                "capability_action": item.capability_action,
                "main_function": "001. AI Orchestrator – Central AI Coordination",
                "operation": item.operation,
                "runtime_status": self._runtime_status(item.operation),
                "capability_handler_registered": (
                    item.capability_key in self.capability_runtime.handlers
                ),
            }
            for item in SUBFUNCTIONS
        ]

    def list_batch_subfunctions(self, parent_id: str | None = None) -> list[dict[str, Any]]:
        """List the registered 005–008 entries with their live OMEGA connection state."""
        items = self.batch_registry.list_subfunctions(parent_id)
        runtime = (
            getattr(self.omega_control_plane, "ai_orchestrator_batch_runtime", None)
            if self.omega_control_plane is not None else None
        )
        return [
            {
                **item,
                "main_function": self.batch_registry.get_parent(item["parent_function_id"])["name"],
                "runtime_status": (
                    "shared_runtime_connected"
                    if runtime is not None
                    and item["group_number"] in runtime._handlers.get(
                        item["parent_function_id"], {}
                    )
                    else "registered_not_connected"
                ),
                "handler_registered": (
                    runtime is not None
                    and item["group_number"] in runtime._handlers.get(
                        item["parent_function_id"], {}
                    )
                ),
                "execution_available": (
                    runtime is not None
                    and item["group_number"] in runtime._handlers.get(
                        item["parent_function_id"], {}
                    )
                ),
                "external_dispatch_enabled": False,
            }
            for item in items
        ]

    def list_all_subfunctions(self) -> list[dict[str, Any]]:
        """List function 001 and the connected catalogs 005–008 in one view."""
        return self.list_subfunctions() + self.list_batch_subfunctions()

    def _execute_batch_subfunction(
        self, subfunction_id: str, *, action: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        item = self.batch_registry.get_subfunction(subfunction_id)
        if item is None:
            raise UnknownSubfunction(subfunction_id)
        if action == "inspect":
            runtime = (
                getattr(self.omega_control_plane, "ai_orchestrator_batch_runtime", None)
                if self.omega_control_plane is not None else None
            )
            handler_registered = (
                runtime is not None
                and item["group_number"] in runtime._handlers.get(item["parent_function_id"], {})
            )
            return {
                **item,
                "main_function": self.batch_registry.get_parent(item["parent_function_id"])["name"],
                "runtime_status": (
                    "shared_runtime_connected" if handler_registered
                    else "registered_not_connected"
                ),
                "handler_registered": handler_registered,
            }
        if action == "status":
            return {
                "subfunction": item,
                "registry_validation": self.batch_registry.validate(),
                "omega_attached": self.omega_control_plane is not None,
                "external_dispatch_enabled": False,
            }
        if action != "run":
            raise UnsupportedSubfunctionOperation(
                f"Action {action!r} is not available for {subfunction_id}; "
                "use inspect, status or run"
            )
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA batch runtime is not attached")
        runtime = getattr(self.omega_control_plane, "ai_orchestrator_batch_runtime", None)
        if (
            runtime is None
            or item["group_number"] not in runtime._handlers.get(item["parent_function_id"], {})
        ):
            raise RuntimeError(f"No executable domain handler is bound for {subfunction_id}")
        tenant_id = payload.get("tenant_id")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required and must be a non-empty string")
        return self.omega_control_plane.execute_ai_orchestrator_batch_subfunction(
            subfunction_id, payload, tenant_id=tenant_id
        )

    def status(self) -> dict[str, Any]:
        connected = sum(
            self._runtime_status(item.operation) == "shared_runtime_connected"
            for item in SUBFUNCTIONS
        )
        batch_validation = self.batch_registry.validate()
        batch_runtime = (
            getattr(self.omega_control_plane, "ai_orchestrator_batch_runtime", None)
            if self.omega_control_plane is not None else None
        )
        connected_batch_subfunctions = (
            sum(
                len(batch_runtime._handlers.get(parent_id, {})) * 20
                for parent_id in batch_validation["per_function"]
            )
            if batch_runtime is not None else 0
        )
        return {
            "main_function": "001. AI Orchestrator – Central AI Coordination",
            "registered_subfunctions": len(SUBFUNCTIONS),
            "connected_batch_functions": batch_validation["main_function_count"],
            "registered_batch_subfunctions": batch_validation["subfunction_count"],
            "connected_batch_subfunctions": connected_batch_subfunctions,
            "registered_batch_domain_handlers": (
                sum(len(handlers) for handlers in batch_runtime._handlers.values())
                if batch_runtime is not None else 0
            ),
            "batch_runtime_connected": connected_batch_subfunctions == 2000,
            "named_subfunctions": sum(
                bool(item.name and item.description) for item in SUBFUNCTIONS
            ),
            "unique_capability_keys": len({item.capability_key for item in SUBFUNCTIONS}),
            "group_counts": {
                group: sum(item.group == group for item in SUBFUNCTIONS)
                for group in dict.fromkeys(item.group for item in SUBFUNCTIONS)
            },
            "shared_runtime_connected_subfunctions": connected,
            "capability_runtime_available": True,
            "registered_executable_handlers": len(self.capability_runtime.handlers),
            "individually_bound_subfunctions": len(self.capability_runtime.handlers),
            "capability_contracts_connected": len(self.capability_runtime.handlers),
            "domain_services_not_attached": sum(
                self._runtime_status(item.operation) == "registered_not_connected"
                for item in SUBFUNCTIONS
            ),
            "providers": list(self.orchestrator.available_providers()),
            "evidence_ledger": self.evidence_store.verify(),
        }

    def list_decision_center_capabilities(
        self, group_number: int | None = None
    ) -> list[dict[str, Any]]:
        """List the 500 capabilities of AI Orchestrator main function 002."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not attached")
        self.capability_runtime.omega_control_plane = self.omega_control_plane
        return self.capability_runtime.list_decision_center_capabilities(group_number)

    def execute_decision_center_capability(
        self,
        subfunction_id: str,
        *,
        tenant_id: str,
        case_id: str,
        payload: dict[str, Any] | None = None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Execute one 002 capability through the attached OMEGA control plane."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not attached")
        self.capability_runtime.omega_control_plane = self.omega_control_plane
        return self.capability_runtime.execute_decision_center_capability(
            subfunction_id, tenant_id=tenant_id, case_id=case_id,
            payload=payload, expected_revision=expected_revision,
        )

    def execute_decision_center_chain(
        self,
        subfunction_ids: list[str],
        *,
        tenant_id: str,
        case_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an ordered 002 capability chain through OMEGA."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not attached")
        self.capability_runtime.omega_control_plane = self.omega_control_plane
        return self.capability_runtime.execute_decision_center_chain(
            subfunction_ids, tenant_id=tenant_id, case_id=case_id, payload=payload
        )

    def execute(
        self,
        subfunction_id: str,
        *,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(action, str) or not action.strip():
            raise ValueError("action must be a non-empty string")
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        data = payload or {}
        tenant_id = data.get("tenant_id", "local-system")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")
        self.evidence_store.append(
            tenant_id=tenant_id, subfunction_id=subfunction_id, action=action, outcome="started"
        )
        try:
            result = self._execute_core(subfunction_id, action=action, payload=data)
        except Exception as exc:
            self.evidence_store.append(
                tenant_id=tenant_id, subfunction_id=subfunction_id, action=action,
                outcome="failed", error_type=type(exc).__name__,
            )
            raise
        digest = hashlib.sha256(
            json.dumps(result, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        self.evidence_store.append(
            tenant_id=tenant_id, subfunction_id=subfunction_id, action=action,
            outcome="succeeded", result_digest=digest,
        )
        return result

    def _execute_core(
        self,
        subfunction_id: str,
        *,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        data = payload or {}
        if subfunction_id.startswith(("ai_orchestrator.005.", "ai_orchestrator.006.",
                                      "ai_orchestrator.007.", "ai_orchestrator.008.")):
            return self._execute_batch_subfunction(
                subfunction_id, action=action, payload=data
            )
        spec = SUBFUNCTION_BY_ID.get(subfunction_id)
        if spec is None:
            raise UnknownSubfunction(subfunction_id)
        tenant_id = data.get("tenant_id")

        if action == "run":
            # Keep late-bound OMEGA and worker services synchronized with app startup.
            self.capability_runtime.agent_fleet = self.agent_fleet
            self.capability_runtime.omega_control_plane = self.omega_control_plane
            self.capability_runtime.task_worker = self.task_worker
            return self.capability_runtime.execute(
                subfunction_id,
                tenant_id=str(data.get("tenant_id", "")),
                payload=data,
            )

        # Operation-specific inspection must run before the generic catalog inspection.
        # These handlers return tenant-scoped runtime records, not catalog metadata.
        if spec.operation in {"tasks", "priority"} and action == "inspect":
            tenant_id = data.get("tenant_id")
            task_id = data.get("task_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            dependencies = self.task_store.list_task_dependencies(
                task_id, tenant_id=tenant_id
            )
            result = {"task": task, "dependencies": dependencies}
            if spec.operation == "priority":
                result["ready"] = task["status"] == "queued" and all(
                    item["status"] == "succeeded" for item in dependencies or []
                )
            return result

        if action == "inspect":
            return {
                "id": spec.subfunction_id,
                "name": spec.name,
                "group": spec.group,
                "domain": spec.domain,
                "description": spec.description,
                "capability_key": spec.capability_key,
                "capability_action": spec.capability_action,
                "main_function": "001. AI Orchestrator – Central AI Coordination",
                "operation": spec.operation,
                "runtime_status": self._runtime_status(spec.operation),
            }

        if spec.operation == "control" and action == "status":
            return self.status()

        if spec.operation == "models" and action == "list":
            return {"providers": list(self.orchestrator.available_providers())}

        if spec.operation == "processes" and action == "run_task":
            if self.task_worker is None:
                return {"available": False, "reason": "task_worker_not_attached"}
            tenant_id = data.get("tenant_id")
            task_id = data.get("task_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            result = self.task_worker.run_task(task_id, tenant_id=tenant_id)
            return {"claimed": result is not None, "task": result}

        if spec.operation == "workflows":
            omega = self.omega_control_plane
            if omega is None:
                return {"available": False, "reason": "omega_control_plane_not_attached"}
            tenant_id = data.get("tenant_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if action == "create":
                objective = data.get("objective")
                max_attempts = data.get("max_attempts", 3)
                if not isinstance(objective, str) or not objective.strip():
                    raise ValueError("objective must be a non-empty string")
                if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
                    raise ValueError("max_attempts must be an integer")
                return omega.create_agent_workflow(objective, max_attempts, tenant_id=tenant_id)
            if action == "list":
                limit = data.get("limit", 100)
                if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
                    raise ValueError("limit must be an integer between 1 and 500")
                items = omega.list_agent_workflows(limit, tenant_id=tenant_id)
                return {"workflows": items, "total": len(items)}
            workflow_id = data.get("workflow_id")
            if not isinstance(workflow_id, str) or not workflow_id.strip():
                raise ValueError("workflow_id is required")
            # Verify tenant ownership before any state-changing OMEGA operation.
            omega.get_agent_workflow(workflow_id, tenant_id=tenant_id)
            if action == "get":
                return omega.get_agent_workflow(workflow_id, tenant_id=tenant_id)
            if action == "approve":
                approved_by = data.get("approved_by")
                if not isinstance(approved_by, str) or not approved_by.strip():
                    raise ValueError("approved_by is required")
                return omega.approve_agent_workflow(workflow_id, approved_by, tenant_id=tenant_id)
            if action == "reconcile":
                return omega.reconcile_agent_workflow(workflow_id, tenant_id=tenant_id)
            if action == "retry_step":
                step_id = data.get("step_id")
                if not isinstance(step_id, str) or not step_id.strip():
                    raise ValueError("step_id is required")
                return omega.retry_agent_workflow_step(workflow_id, step_id, tenant_id=tenant_id)
            if action == "review_step":
                step_id = data.get("step_id")
                outcome = data.get("outcome")
                reviewer = data.get("reviewer")
                if not all(
                    isinstance(value, str) and value.strip()
                    for value in (step_id, outcome, reviewer)
                ):
                    raise ValueError("step_id, outcome and reviewer are required")
                return omega.review_agent_workflow_step(
                    workflow_id, step_id, outcome,
                    findings=str(data.get("findings", "")), reviewer=reviewer,
                    tenant_id=tenant_id,
                )
            if action == "pause":
                description = data.get("description")
                if not isinstance(description, str) or not description.strip():
                    raise ValueError("description is required")
                return omega.pause_agent_workflow(
                    workflow_id, description, str(data.get("severity", "high")),
                    tenant_id=tenant_id,
                )
            if action == "resume":
                return omega.resume_agent_workflow(workflow_id, tenant_id=tenant_id)
            if action == "cancel":
                return omega.cancel_agent_workflow(workflow_id, tenant_id=tenant_id)
            raise UnsupportedSubfunctionOperation(
                f"Action {action!r} is not available for {subfunction_id} (workflows)"
            )

        if spec.operation == "monitoring" and action == "status":
            # An unattached optional service has a meaningful unavailable status even
            # when no tenant-scoped query can be made yet.
            if self.omega_control_plane is None:
                return {"available": False, "reason": "omega_control_plane_not_attached"}
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            omega_status = self.omega_control_plane.status(tenant_id=tenant_id)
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

        if spec.operation == "monitoring" and action == "evidence_list":
            tenant_id = data.get("tenant_id")
            limit = data.get("limit", 100)
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            return {
                "items": self.evidence_store.list(tenant_id=tenant_id, limit=limit),
                "tenant_id": tenant_id,
                "limit": limit,
            }

        if spec.operation == "monitoring" and action == "evidence_verify":
            return self.evidence_store.verify()

        if spec.operation == "monitoring" and action == "audit_integrity":
            if self.omega_control_plane is None:
                return {"available": False, "reason": "omega_control_plane_not_attached"}
            return self.omega_control_plane.audit_integrity()

        if spec.operation == "agents" and action == "task_list":
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if self.agent_fleet is None:
                raise RuntimeError("Agent fleet is not attached")
            limit = data.get("limit", 100)
            return {
                "tasks": self.agent_fleet.store.list_tasks(
                    limit, tenant_id=tenant_id
                )
            }

        if spec.operation == "agents" and action == "task_status":
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if self.agent_fleet is None:
                raise RuntimeError("Agent fleet is not attached")
            task_id = data.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.agent_fleet.store.get_task(
                task_id, tenant_id=tenant_id
            )
            if task is None:
                raise KeyError("Agent task not found in tenant")
            return {"task": task}

        if spec.operation == "agents" and action == "task_cancel":
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if self.agent_fleet is None:
                raise RuntimeError("Agent fleet is not attached")
            task_id = data.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.agent_fleet.store.request_cancel(
                task_id, tenant_id=tenant_id
            )
            return {"task": task}

        if spec.operation == "agents" and action == "task_retry":
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if self.agent_fleet is None:
                raise RuntimeError("Agent fleet is not attached")
            task_id = data.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.agent_fleet.store.retry_task(
                task_id, tenant_id=tenant_id
            )
            return {"task": task}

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
            # Report an absent optional fleet before requiring tenant context for a
            # fleet query. Once attached, all status reads remain tenant-scoped.
            if self.agent_fleet is None:
                return {
                    "available": False,
                    "reason": "agent_fleet_not_attached",
                    "agent_count": len(list_agents()),
                    "configured_handler_count": 0,
                }
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            fleet_status = self.agent_fleet.status(tenant_id=tenant_id)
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

        if spec.operation == "collaboration" and action == "compare":
            prompt = data.get("prompt")
            routes = data.get("routes")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if not isinstance(routes, list) or not 2 <= len(routes) <= 8:
                raise ValueError(
                    "routes must contain between 2 and 8 explicit provider/model pairs"
                )
            timeout = data.get("timeout", 60.0)
            if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
                raise ValueError("timeout must be a positive number")
            results = []
            seen = set()
            for route in routes:
                if not isinstance(route, dict):
                    raise ValueError("each route must be an object")
                provider = route.get("provider")
                model = route.get("model")
                if not isinstance(provider, str) or not provider.strip():
                    raise ValueError("every route requires an explicit provider")
                if not isinstance(model, str) or not model.strip():
                    raise ValueError("every route requires an explicit model")
                key = (provider.strip(), model.strip())
                if key in seen:
                    raise ValueError("provider/model routes must be unique")
                seen.add(key)
                tenant_id = str(data.get("tenant_id", "local-system"))
                if self.capability_runtime.is_provider_isolated(tenant_id, key[0]):
                    results.append({
                        "provider": key[0],
                        "model": key[1],
                        "status": "failed",
                        "error": "provider_isolated",
                    })
                    continue
                try:
                    generated = self.orchestrator.generate(
                        GenerationRequest(
                            prompt=prompt,
                            provider=key[0],
                            model=key[1],
                            timeout=float(timeout),
                        )
                    )
                    results.append({
                        "provider": generated.provider,
                        "model": generated.model,
                        "status": "succeeded",
                        "text": generated.text,
                    })
                except Exception as exc:
                    results.append({
                        "provider": key[0],
                        "model": key[1],
                        "status": "failed",
                        "error": type(exc).__name__,
                    })
            return {
                "comparison_count": len(results),
                "success_count": sum(item["status"] == "succeeded" for item in results),
                "failure_count": sum(item["status"] == "failed" for item in results),
                "results": results,
                "fallback_used": False,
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
            tenant_id = str(data.get("tenant_id", "local-system"))
            if self.capability_runtime.is_provider_isolated(tenant_id, provider):
                raise ValueError("provider is isolated for this tenant")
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
            priority = data.get("priority", 0)
            depends_on = data.get("depends_on", [])
            if isinstance(priority, bool) or not isinstance(priority, int):
                raise ValueError("priority must be an integer")
            if not isinstance(depends_on, list):
                raise ValueError("depends_on must be a list of task IDs")
            return self.task_store.create_task(
                prompt=prompt, provider=provider, model=model, tenant_id=tenant_id,
                priority=priority, depends_on=depends_on,
            )

        if spec.operation == "priority":
            tenant_id = data.get("tenant_id")
            task_id = data.get("task_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            if action == "set_priority":
                priority = data.get("priority")
                if isinstance(priority, bool) or not isinstance(priority, int):
                    raise ValueError("priority must be an integer")
                updated = self.task_store.set_task_priority(
                    task_id, priority, tenant_id=tenant_id
                )
                if updated is None:
                    raise KeyError("Queued task not found in tenant")
                return updated
            if action == "add_dependency":
                dependency_id = data.get("depends_on_task_id")
                if not isinstance(dependency_id, str) or not dependency_id.strip():
                    raise ValueError("depends_on_task_id is required")
                self.task_store.add_task_dependency(
                    task_id, dependency_id, tenant_id=tenant_id
                )
                return {
                    "task_id": task_id,
                    "depends_on_task_id": dependency_id,
                    "created": True,
                }
            if action == "list_dependencies":
                dependencies = self.task_store.list_task_dependencies(
                    task_id, tenant_id=tenant_id
                )
                if dependencies is None:
                    raise KeyError("Task not found in tenant")
                return {"task_id": task_id, "dependencies": dependencies}
            if action == "inspect":
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                dependencies = self.task_store.list_task_dependencies(
                    task_id, tenant_id=tenant_id
                )
                return {
                    "task": task,
                    "dependencies": dependencies,
                    "ready": task["status"] == "queued" and all(
                        item["status"] == "succeeded" for item in dependencies or []
                    ),
                }
            raise UnsupportedSubfunctionOperation(
                f"Action {action!r} is not available for {subfunction_id} (priority)"
            )

        if spec.operation == "tasks":
            tenant_id = data.get("tenant_id")
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError("tenant_id is required and must be a non-empty string")
            if action == "list":
                limit = data.get("limit", 50)
                if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
                    raise ValueError("limit must be an integer between 1 and 500")
                return {"tasks": self.task_store.list_tasks(limit=limit, tenant_id=tenant_id)}
            if action == "inspect":
                task_id = data.get("task_id")
                if not isinstance(task_id, str) or not task_id.strip():
                    raise ValueError("task_id is required")
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                dependencies = self.task_store.list_task_dependencies(
                    task_id, tenant_id=tenant_id
                )
                return {"task": task, "dependencies": dependencies}
            if action == "queue_summary":
                tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
                status_counts: dict[str, int] = {}
                priority_counts: dict[str, int] = {}
                for task in tasks:
                    status = str(task["status"])
                    priority = str(task.get("priority", 0))
                    status_counts[status] = status_counts.get(status, 0) + 1
                    priority_counts[priority] = priority_counts.get(priority, 0) + 1
                return {
                    "tenant_id": tenant_id,
                    "task_count": len(tasks),
                    "status_counts": status_counts,
                    "priority_counts": priority_counts,
                }

        raise UnsupportedSubfunctionOperation(
            f"Action {action!r} is not available for {subfunction_id} ({spec.operation})"
        )

    async def execute_async(
        self,
        subfunction_id: str,
        *,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not isinstance(action, str) or not action.strip():
            raise ValueError("action must be a non-empty string")
        if payload is not None and not isinstance(payload, dict):
            raise ValueError("payload must be an object")
        data = payload or {}
        tenant_id = data.get("tenant_id", "local-system")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id must be a non-empty string")
        self.evidence_store.append(
            tenant_id=tenant_id, subfunction_id=subfunction_id, action=action, outcome="started"
        )
        try:
            result = await self._execute_async_core(
                subfunction_id, action=action, payload=data
            )
        except Exception as exc:
            self.evidence_store.append(
                tenant_id=tenant_id, subfunction_id=subfunction_id, action=action,
                outcome="failed", error_type=type(exc).__name__,
            )
            raise
        digest = hashlib.sha256(
            json.dumps(result, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        self.evidence_store.append(
            tenant_id=tenant_id, subfunction_id=subfunction_id, action=action,
            outcome="succeeded", result_digest=digest,
        )
        return result

    async def _execute_async_core(
        self,
        subfunction_id: str,
        *,
        action: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        data = payload or {}
        if subfunction_id.startswith(("ai_orchestrator.005.", "ai_orchestrator.006.",
                                      "ai_orchestrator.007.", "ai_orchestrator.008.")):
            return self._execute_batch_subfunction(
                subfunction_id, action=action, payload=data
            )
        spec = SUBFUNCTION_BY_ID.get(subfunction_id)
        if spec is None:
            raise UnknownSubfunction(subfunction_id)
        tenant_id = data.get("tenant_id")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required and must be a non-empty string")
        if spec.operation == "agents" and action == "dispatch":
            if self.agent_fleet is None:
                raise RuntimeError("Agent fleet is not attached")
            task = await self.agent_fleet.run_one(tenant_id=tenant_id)
            if task is None:
                return {"available": True, "dispatched": False, "tenant_id": tenant_id}
            return {
                "available": True,
                "dispatched": True,
                "task": task.__dict__,
            }
        if spec.operation != "workflows" or action != "dispatch":
            raise UnsupportedSubfunctionOperation(
                f"Async action {action!r} is not available for {subfunction_id}"
            )
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA workflow runtime is not attached")
        workflow_id = data.get("workflow_id")
        if not isinstance(workflow_id, str) or not workflow_id.strip():
            raise ValueError("workflow_id is required")
        # Tenant ownership is checked before the OMEGA dispatcher can mutate state.
        self.omega_control_plane.get_agent_workflow(workflow_id, tenant_id=tenant_id)
        result = await self.omega_control_plane.dispatch_agent_workflow(
            workflow_id, tenant_id=tenant_id
        )
        return result

    def _runtime_status(self, operation: str) -> str:
        if operation in {"control", "models", "collaboration", "requests", "tasks", "priority"}:
            return "shared_runtime_connected"
        if operation == "processes" and self.task_worker is not None:
            return "shared_runtime_connected"
        if operation == "agents" and self.agent_fleet is not None:
            return "shared_runtime_connected"
        if operation in {"monitoring", "workflows"} and self.omega_control_plane is not None:
            return "shared_runtime_connected"
        return "registered_not_connected"
