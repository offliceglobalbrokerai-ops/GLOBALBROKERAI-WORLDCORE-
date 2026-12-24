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

    def dispatch_work(self, task_id: str, agent_id: str, objective: str) -> dict[str, Any]:
        return self.assign_agent(task_id, agent_id, objective)

    def manage_teams(self) -> dict[str, Any]:
        from worldcore.agents import AGENTS
        teams: dict[str, list[dict[str, str]]] = {}
        for agent in AGENTS:
            teams.setdefault(agent.domain, []).append(
                {"agent_id": agent.agent_id, "name": agent.name}
            )
        return {"teams": [{"domain": key, "agents": value}
                          for key, value in sorted(teams.items())],
                "team_count": len(teams), "agent_count": len(AGENTS)}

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

    def evaluate_evidence(self, evidence: list[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(evidence, list) or not evidence:
            raise ValueError("evidence must be a non-empty list")
        valid = all(isinstance(item, dict) and bool(item) for item in evidence)
        return {"evidence_count": len(evidence), "structurally_valid": valid,
                "human_verification_required": True, "execution_authorized": False}

    def review_decision(self, subject: str, outcome: str, reviewer: str = "operator",
                        rationale: str = "") -> dict[str, Any]:
        if outcome not in {"accepted", "rejected", "needs_revision"}:
            raise ValueError("unsupported decision review outcome")
        return self.omega.record_decision(
            "review:" + subject, outcome, rationale or "Human decision review recorded.",
            actor=reviewer,
        )

    def forward_decision(self, decision_id: str, recipient: str) -> dict[str, Any]:
        if not decision_id.strip() or not recipient.strip():
            raise ValueError("decision_id and recipient are required")
        event = self.omega.kernel.record_event(
            "omega.decision.forwarded",
            {"decision_id": decision_id, "recipient": recipient},
            actor_id="omega",
        )
        return {"forwarded": True, "decision_id": decision_id,
                "recipient": recipient, "event": event}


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

    def search(self, query: str, limit: int = 100) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query is required")
        needle = query.casefold()
        decisions = self.omega.list_decisions(limit=limit)
        conflicts = self.omega.list_context_conflicts(limit=limit)
        matches = [item for item in decisions if needle in str(item).casefold()]
        matches += [item for item in conflicts if needle in str(item).casefold()]
        return {"query": query, "results": matches[:limit], "count": len(matches)}

    def verify_sources(self, evidence_refs: list[str]) -> dict[str, Any]:
        if not isinstance(evidence_refs, list) or any(not isinstance(x, str) or not x.strip() for x in evidence_refs):
            raise ValueError("evidence_refs must be a list of non-empty strings")
        known = {
            ref
            for decision in self.omega.list_decisions(limit=500)
            for evidence in decision.get("evidence", [])
            if isinstance(evidence, dict)
            for ref in evidence.get("evidence_refs", [])
        }
        return {"sources": [{"reference": ref, "known_in_omega_context": ref in known}
                            for ref in evidence_refs],
                "human_source_verification_required": True}

    def verify_information(self, content: str, evidence_refs: list[str] | None = None) -> dict[str, Any]:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("content is required")
        refs = evidence_refs or []
        if not isinstance(refs, list) or any(not isinstance(x, str) or not x.strip() for x in refs):
            raise ValueError("evidence_refs must be a list of non-empty strings")
        return {"content_present": True, "evidence_reference_count": len(refs),
                "automatically_verified": False, "human_verification_required": True}


class SecurityService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def check_access(self, module_id: str, capability: str) -> dict[str, Any]:
        return {"module_id": module_id, "capability": capability,
                "allowed": self.omega.kernel.policy.is_allowed(module_id, capability)}

    def detect_anomaly(self) -> dict[str, Any]:
        health = self.omega.kernel.health.report()
        status = str(health.get("status", health.get("state", "unknown"))).casefold()
        anomaly = status not in {"healthy", "ok", "ready"}
        return {"anomaly_detected": anomaly, "health_status": status,
                "health_report": health, "automated_remediation": False}

    def record_security_event(self, event_type: str, details: dict[str, Any] | None = None,
                              actor: str = "omega") -> dict[str, Any]:
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type is required")
        event = self.omega.kernel.record_event(
            "omega.security." + event_type.strip()[:80],
            details or {}, actor_id=actor,
        )
        return {"recorded": True, "event": event}

    def update_policy(self, module_id: str, capability: str, action: str) -> dict[str, Any]:
        if action == "grant":
            changed = self.omega.kernel.policy.grant(module_id, capability)
        elif action == "revoke":
            changed = self.omega.kernel.policy.revoke(module_id, capability)
        else:
            raise ValueError("action must be grant or revoke")
        self.omega.kernel.record_event(
            "omega.security.policy." + action,
            {"module_id": module_id, "capability": capability, "changed": bool(changed)},
            actor_id="omega",
        )
        return {"module_id": module_id, "capability": capability,
                "action": action, "changed": bool(changed)}

    def assess_threat(self, description: str) -> dict[str, Any]:
        plan = self.omega.brain.plan(description).to_dict()
        return {"description": description, "domain": plan["domain"],
                "risk_level": plan["risk_level"], "approval_required": plan["approval_required"],
                "execution_authorized": False}

    def run_security_audit(self) -> dict[str, Any]:
        return {"audit_integrity": self.omega.audit_integrity(),
                "capability_grants": self.omega.kernel.policy.list_grants()}


class MonitoringService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def measure_performance(self) -> dict[str, Any]:
        return {"health": self.omega.kernel.health.report(),
                "agent_fleet": self.omega.agent_fleet.status()}

    def measure_resources(self) -> dict[str, Any]:
        return self.omega.kernel.health.report()

    def classify_error(self, error: str) -> dict[str, Any]:
        if not isinstance(error, str) or not error.strip():
            raise ValueError("error description is required")
        value = error.casefold()
        category = ("security" if any(k in value for k in ("unauthorized", "permission", "policy", "attack"))
                    else "storage" if any(k in value for k in ("database", "disk", "sqlite", "backup"))
                    else "network" if any(k in value for k in ("network", "timeout", "connection"))
                    else "runtime")
        return {"category": category, "error": error, "automatic_repair": False}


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

    def manage_queue(self, limit: int = 100) -> dict[str, Any]:
        tasks = self.omega.agent_fleet.store.list_tasks(limit)
        return {"tasks": tasks, "count": len(tasks),
                "queued": sum(task.get("state") == "queued" for task in tasks)}

    def allocate_resources(self, requested_workers: int = 1) -> dict[str, Any]:
        if not isinstance(requested_workers, int) or requested_workers < 1:
            raise ValueError("requested_workers must be a positive integer")
        available = self.omega.agent_fleet.max_concurrency
        return {"requested_workers": requested_workers,
                "allocated_workers": min(requested_workers, available),
                "capacity": available, "dispatch_authorized": False}


class EventBusService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def publish_module_message(self, name: str, payload: dict[str, Any],
                               actor: str = "omega") -> dict[str, Any]:
        event = self.omega.kernel.record_event(name, payload, actor_id=actor)
        return {"published": True, "event": event}

    def process_event(self, event_name: str, payload: dict[str, Any],
                      actor: str = "omega") -> dict[str, Any]:
        event = self.omega.kernel.record_event(event_name, payload, actor_id=actor)
        return {"processed": True, "event": event}


class IncidentService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def coordinate_incident(self, incident_id: str, description: str,
                            severity: str = "high") -> dict[str, Any]:
        if not incident_id.strip() or not description.strip():
            raise ValueError("incident_id and description are required")
        return self.omega.create_context_conflict(
            subject="incident:" + incident_id, description=description,
            severity=severity, source_type="security_incident", source_id=incident_id,
        )


class DiagnosticsService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def classify_error(self, error: str) -> dict[str, Any]:
        return MonitoringService(self.omega).classify_error(error)


class ApprovalService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def process_approval(self, subject: str, outcome: str, approver: str,
                         rationale: str = "") -> dict[str, Any]:
        if outcome not in {"approved", "rejected"}:
            raise ValueError("outcome must be approved or rejected")
        return self.omega.record_decision(
            "approval:" + subject, outcome, rationale or "Human approval recorded.",
            actor=approver,
        )


class SchedulerService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def manage_deadlines(self, task_id: str, due_at: str, actor: str = "operator") -> dict[str, Any]:
        if not task_id.strip() or not due_at.strip():
            raise ValueError("task_id and due_at are required")
        return self.omega.record_decision(
            "deadline:" + task_id, due_at, "Task deadline registered in OMEGA context.",
            actor=actor,
        )

    def allocate_resources(self, requested_workers: int = 1) -> dict[str, Any]:
        if not isinstance(requested_workers, int) or requested_workers < 1:
            raise ValueError("requested_workers must be a positive integer")
        capacity = self.omega.agent_fleet.max_concurrency
        return {"requested_workers": requested_workers,
                "allocated_workers": min(requested_workers, capacity),
                "capacity": capacity, "dispatch_authorized": False}


class RecoveryService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def coordinate_repair(self, description: str, actor: str = "omega") -> dict[str, Any]:
        if not description.strip():
            raise ValueError("description is required")
        event = self.omega.kernel.record_event(
            "omega.recovery.repair_requested", {"description": description},
            actor_id=actor,
        )
        return {"repair_plan_recorded": True, "execution_started": False, "event": event}

    def recover(self, stale_after_seconds: int = 900) -> dict[str, Any]:
        recovered = self.omega.agent_fleet.store.recover_stale_tasks(stale_after_seconds)
        return {"recovered_stale_agent_tasks": recovered,
                "stale_after_seconds": stale_after_seconds}


class BackupService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def verify_backup(self, backup_path: str) -> dict[str, Any]:
        import sqlite3
        from pathlib import Path
        path = Path(backup_path).expanduser()
        if not path.is_file():
            raise FileNotFoundError("backup file does not exist")
        with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
            result = db.execute("PRAGMA integrity_check").fetchone()
        valid = bool(result and result[0] == "ok")
        return {"backup_path": str(path), "valid": valid,
                "integrity_result": result[0] if result else "no_result"}


class QualityService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def run_quality_check(self) -> dict[str, Any]:
        return {"function_registry": self.omega.validate_function_links(),
                "audit_integrity": self.omega.audit_integrity(),
                "kernel_health": self.omega.kernel.health.report(),
                "production_ready": False}


class ReleaseService:
    def __init__(self, omega: Any) -> None:
        self.omega = omega

    def plan_roadmap(self, objective: str) -> dict[str, Any]:
        return self.omega.plan_objective(objective)


def build_native_service_bindings(omega: Any) -> dict[str, object]:
    """Return only real service objects with implemented adapter methods."""
    from worldcore.omega_external_services import (
        ApiGateway, ExtendedReleaseService, ExtendedWorkflowService,
        FunctionRegistryService, IdentityService, IntegrationGateway,
        PluginEngineService, ServiceGateway, TestService,
    )
    return {
        "agent_fleet": AgentFleetService(omega),
        "decision_engine": DecisionService(omega),
        "knowledge_store": KnowledgeService(omega),
        "security_service": SecurityService(omega),
        "monitoring_service": MonitoringService(omega),
        "workflow_service": WorkflowService(omega),
        "message_bus": EventBusService(omega),
        "event_bus": EventBusService(omega),
        "quality_service": QualityService(omega),
        "incident_service": IncidentService(omega),
        "diagnostics_service": DiagnosticsService(omega),
        "approval_service": ApprovalService(omega),
        "scheduler": SchedulerService(omega),
        "recovery_service": RecoveryService(omega),
        "backup_service": BackupService(omega),
        "release_service": ExtendedReleaseService(omega),
        "workflow_service": ExtendedWorkflowService(omega),
        "function_registry": FunctionRegistryService(omega),
        "identity_service": IdentityService(omega),
        "service_gateway": ServiceGateway(omega),
        "api_gateway": ApiGateway(omega),
        "plugin_engine": PluginEngineService(omega),
        "integration_gateway": IntegrationGateway(omega),
        "test_service": TestService(omega),
    }
