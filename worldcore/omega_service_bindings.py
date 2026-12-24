"""Native OMEGA service bindings for adapter contracts.

Only capabilities backed by existing local OMEGA/kernel components are exposed.
Unavailable capabilities remain disconnected instead of being represented by
placeholder services.
"""
from __future__ import annotations

from typing import Any


class AgentFleetService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def assign_agent(self, task_id: str, agent_id: str, objective: str) -> dict[str, Any]:
        if not all(isinstance(v, str) and v.strip() for v in (task_id, agent_id, objective)):
            raise ValueError("task_id, agent_id and objective are required")
        row = self.omega.agent_fleet.store.create_task(task_id, agent_id, objective)
        return {"task_id": row["task_id"], "agent_id": row["agent_id"], "state": row["state"]}

    def list_work(self, limit: int = 100) -> dict[str, Any]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        tasks = self.omega.agent_fleet.store.list_tasks(limit)
        return {"tasks": tasks, "count": len(tasks)}

    def evaluate_result(self, task_id: str, outcome: str, findings: str = "") -> dict[str, Any]:
        return self.omega.review_agent_task(task_id, outcome, findings)

    def approve_result(self, task_id: str, findings: str = "", reviewer: str = "omega") -> dict[str, Any]:
        return self.omega.review_agent_task(task_id, "accepted", findings, reviewer=reviewer)


class DecisionService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def evaluate(self, subject: str, options: list[dict[str, Any]], budget: float | None = None,
                 actor: str = "omega") -> dict[str, Any]:
        return self.omega.evaluate_decision(subject, options, budget=budget, actor=actor)

    def compare_options(self, subject: str, options: list[dict[str, Any]],
                        budget: float | None = None) -> dict[str, Any]:
        return self.omega.decision_engine.evaluate(subject, options, budget=budget)

    def assess_risk(self, subject: str, options: list[dict[str, Any]]) -> dict[str, Any]:
        result = self.omega.decision_engine.evaluate(subject, options)
        return {"subject": subject, "ranked_options": result["ranked_options"],
                "reason_codes": result["reason_codes"], "approval_required": result["approval_required"],
                "execution_authorized": False}

    def explain_decision(self, subject: str, options: list[dict[str, Any]]) -> dict[str, Any]:
        result = self.omega.decision_engine.evaluate(subject, options)
        return {"subject": subject, "scoring": result["scoring"],
                "ranked_options": result["ranked_options"], "reason_codes": result["reason_codes"]}


class KnowledgeService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def write_memory(self, subject: str, content: str, actor: str = "omega") -> dict[str, Any]:
        return self.omega.record_decision(subject, content, "Stored as an explicit OMEGA context record.", actor=actor)

    def link_knowledge(self, source: str, target: str, relation: str,
                       rationale: str = "") -> dict[str, Any]:
        return self.omega.link_modules(source, target, relation, rationale)

    def update_context(self, subject: str, content: str, actor: str = "omega") -> dict[str, Any]:
        return self.omega.record_decision(subject, content, "Context update recorded.", actor=actor)

    def detect_conflicts(self, status: str = "open", limit: int = 100) -> dict[str, Any]:
        items = self.omega.list_context_conflicts(status, limit)
        return {"conflicts": items, "count": len(items)}

    def resolve_conflicts(self, conflict_id: str, resolution: str) -> dict[str, Any]:
        return self.omega.resolve_context_conflict(conflict_id, resolution)


class SecurityService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def check_access(self, module_id: str, capability: str) -> dict[str, Any]:
        return {"module_id": module_id, "capability": capability,
                "allowed": self.omega.kernel.policy.is_allowed(module_id, capability)}

    def record_security_event(self, event_type: str, details: dict[str, Any] | None = None,
                              actor: str = "omega") -> dict[str, Any]:
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type is required")
        event = self.omega.kernel.record_event(
            "omega.security." + event_type.strip()[:80],
            details or {}, actor_id=actor,
        )
        return {"recorded": True, "event": event}


class MonitoringService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def measure_performance(self) -> dict[str, Any]:
        return {"health": self.omega.kernel.health.report(),
                "agent_fleet": self.omega.agent_fleet.status()}

    def measure_resources(self) -> dict[str, Any]:
        return self.omega.kernel.health.report()


class WorkflowService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def manage_workflow(self, objective: str, max_attempts: int = 3) -> dict[str, Any]:
        return self.omega.create_agent_workflow(objective, max_attempts)

    def get_task_progress(self, workflow_id: str) -> dict[str, Any]:
        return self.omega.get_agent_workflow(workflow_id)

    def handoff_task(self, workflow_id: str, step_id: str, outcome: str,
                     findings: str = "", reviewer: str = "operator") -> dict[str, Any]:
        return self.omega.review_agent_workflow_step(
            workflow_id, step_id, outcome, findings, reviewer
        )

    def verify_completion(self, workflow_id: str) -> dict[str, Any]:
        return self.omega.reconcile_agent_workflow(workflow_id)


class EventBusService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def publish_module_message(self, name: str, payload: dict[str, Any],
                               actor: str = "omega") -> dict[str, Any]:
        event = self.omega.kernel.record_event(name, payload, actor_id=actor)
        return {"published": True, "event": event}


def build_native_service_bindings(omega: Any) -> dict[str, object]:
    """Return only real service objects with implemented adapter methods."""
    return {
        "agent_fleet": AgentFleetService(omega),
        "decision_engine": DecisionService(omega),
        "knowledge_store": KnowledgeService(omega),
        "security_service": SecurityService(omega),
        "monitoring_service": MonitoringService(omega),
        "workflow_service": WorkflowService(omega),
        "message_bus": EventBusService(omega),
    }
