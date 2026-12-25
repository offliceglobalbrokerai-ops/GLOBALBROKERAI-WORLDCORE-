"""OMEGA supervisory control plane for WORLDCORE module lifecycle."""

from __future__ import annotations

from functools import wraps
from typing import Any

from worldcore.kernel import Kernel, ModuleState, ModuleDescriptor
from worldcore.kernel.events import Event
from worldcore.component_registry import list_pinned_components
from worldcore.agents import AgentFleet
from worldcore.omega_brain import OmegaCentralBrain
from worldcore.omega_function_registry import OmegaFunctionRegistry
from worldcore.omega_function_runtime import OmegaSubfunctionRuntime
from worldcore.omega_context import OmegaContextStore
from worldcore.omega_coordination import OmegaCoordinationEngine
from worldcore.omega_decision import OmegaDecisionEngine
from worldcore.omega_decision_center import OmegaDecisionCenter
from worldcore.omega_decision_function import (
    OmegaDecisionFunctionRegistry,
    OmegaDecisionFunctionRuntime,
)
from worldcore.omega_governance_function import (
    OmegaGovernanceFunctionRegistry,
    OmegaGovernanceFunctionRuntime,
)
from worldcore.omega_execution_function import OmegaExecutionFunctionRuntime
from worldcore.omega_execution_function_registry import OmegaExecutionFunctionRegistry
from worldcore.ai_orchestrator_batch_registry import AIOrchestratorBatchRegistry
from worldcore.ai_orchestrator_batch_runtime import AIOrchestratorBatchRuntime
from worldcore.omega_evidence_function import OmegaEvidenceFunctionRuntime
from worldcore.omega_evidence_function_registry import OmegaEvidenceFunctionRegistry
from worldcore.omega_service_bindings import build_native_service_bindings


def _serialized_omega_mutation(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self.kernel._mutation_lock:
            return method(self, *args, **kwargs)
    return wrapped


class OmegaControlPlane:
    """Central, persistent control surface over the kernel's declarative modules.

    OMEGA is the supervisory authority for lifecycle requests made through its
    API. The kernel remains the enforcement and persistence mechanism. Neither
    layer imports or executes module code.
    """

    module_id = "worldcore.omega"
    version = "1.0.0"

    def __init__(self, kernel: Kernel) -> None:
        self.kernel = kernel
        self.brain = OmegaCentralBrain()
        self.function_registry = OmegaFunctionRegistry()
        self.decision_engine = OmegaDecisionEngine()
        decision_database_path = (
            ":memory:"
            if kernel.store.database_path == ":memory:"
            else f"{kernel.store.database_path}.decision-center.sqlite3"
        )
        self.decision_center = OmegaDecisionCenter(decision_database_path)
        self.decision_function_registry = OmegaDecisionFunctionRegistry()
        self.governance_function_registry = OmegaGovernanceFunctionRegistry()
        self.execution_function_registry = OmegaExecutionFunctionRegistry()
        self.evidence_function_registry = OmegaEvidenceFunctionRegistry()
        self.context = OmegaContextStore(kernel.store.database_path)
        self._services: dict[str, object] = {}
        agent_database_path = (
            ":memory:"
            if kernel.store.database_path == ":memory:"
            else f"{kernel.store.database_path}.agents.sqlite3"
        )
        self.agent_fleet = AgentFleet(
            max_concurrency=4, database_path=agent_database_path
        )
        self.coordination = OmegaCoordinationEngine(
            self.brain,
            self.agent_fleet,
            self.context,
            kernel.store.database_path,
            lambda name, payload, actor: self.kernel.record_event(
                name, payload, actor_id=actor
            ),
        )
        current = kernel.registry.get(self.module_id)
        if current is None:
            current = kernel.register_module(self.module_id, self.version)
        if current.state is not ModuleState.ENABLED:
            kernel.enable_module(self.module_id)
        self._services = build_native_service_bindings(self)
        self._decision_center_services: dict[str, object] = {}
        self.subfunction_runtime = OmegaSubfunctionRuntime(self)
        self.decision_function_runtime = OmegaDecisionFunctionRuntime(self)
        self.governance_function_runtime = OmegaGovernanceFunctionRuntime(self)
        self.execution_function_runtime = OmegaExecutionFunctionRuntime(self)
        self.ai_orchestrator_batch_registry = AIOrchestratorBatchRegistry()
        self.ai_orchestrator_batch_runtime = AIOrchestratorBatchRuntime(
            kernel.store.database_path, self.ai_orchestrator_batch_registry
        )
        self.evidence_function_runtime = OmegaEvidenceFunctionRuntime(self)
        self.evidence_function_runtime.synchronize([
            self.function_registry,
            self.decision_function_registry,
            self.governance_function_registry,
            self.execution_function_registry,
            self.evidence_function_registry,
        ])

    def bind_decision_center_services(
        self, services: dict[str, object] | None = None
    ) -> None:
        """Bind native and explicitly supplied trusted adapters to Decision Center."""
        self._require_authority()
        if services is not None:
            if not isinstance(services, dict):
                raise TypeError("decision center services must be a mapping")
            for name, service in services.items():
                if (
                    not isinstance(name, str) or not name
                    or not name.replace("_", "").isalnum()
                ):
                    raise ValueError("service names must be non-empty identifiers")
                if service is None:
                    raise ValueError(f"service {name!r} is not initialized")
            self._decision_center_services.update(services)
        self.decision_center.bind_services({
            **self._services,
            **self._decision_center_services,
        })

    def list_orchestrator_decision_capabilities(self, group_number: int | None = None):
        self._require_authority()
        return self.decision_center.list_subfunctions(group_number)

    def execute_orchestrator_decision_capability(
        self, function_id: str, payload: dict[str, Any] | None = None,
        tenant_id: str = "default", case_id: str = "default",
        expected_revision: int | None = None,
    ):
        self._require_authority()
        self.bind_decision_center_services()
        result = self.decision_center.execute(
            function_id, tenant_id=tenant_id, case_id=case_id,
            payload=payload if payload is not None else {},
            expected_revision=expected_revision,
        )
        self.kernel.record_event(
            "omega.orchestrator_decision.capability.executed",
            {"function_id": function_id, "tenant_id": tenant_id, "case_id": case_id,
             "status": result.get("status"), "revision": result.get("revision")},
            actor_id="omega",
        )
        return result

    def execute_orchestrator_decision_chain(
        self, function_ids: list[str], payload: dict[str, Any] | None = None,
        tenant_id: str = "default", case_id: str = "default",
    ):
        self._require_authority()
        self.bind_decision_center_services()
        result = self.decision_center.execute_chain(
            function_ids, tenant_id=tenant_id, case_id=case_id, payload=payload or {}
        )
        self.kernel.record_event(
            "omega.orchestrator_decision.chain.executed",
            {"function_ids": function_ids, "tenant_id": tenant_id, "case_id": case_id,
             "executed_count": result.get("executed_count")},
            actor_id="omega",
        )
        return result

    def record_decision(self, subject: str, decision: str, rationale: str = "", evidence=None, actor: str = "omega"):
        self._require_authority()
        result = self.context.record_decision(subject, decision, rationale, evidence, actor)
        self.kernel.record_event(
            "omega.context.decision.recorded",
            {"decision_id": result["decision_id"], "subject": subject,
             "decision": decision, "conflict_id": (result.get("conflict") or {}).get("conflict_id")},
            actor_id=actor,
        )
        return result

    def list_decisions(self, subject: str | None = None, limit: int = 100):
        self._require_authority()
        return self.context.list_decisions(subject, limit)

    def link_modules(self, source_module: str, target_module: str, relation: str, rationale: str = ""):
        self._require_authority()
        result = self.context.link_modules(source_module, target_module, relation, rationale)
        self.kernel.record_event(
            "omega.context.module_relation.recorded",
            {"relation_id": result["relation_id"], "source_module": source_module,
             "target_module": target_module, "relation": relation},
            actor_id="omega",
        )
        return result

    def list_module_relations(self, module_id: str | None = None, limit: int = 500):
        self._require_authority()
        return self.context.list_module_relations(module_id, limit)

    def module_dependency_graph(self):
        self._require_authority()
        modules = self.kernel.list_modules()
        nodes = [
            {"module_id": item.module_id, "version": item.version, "state": item.state.value}
            for item in modules
        ]
        edges = [
            {"source_module": item.module_id, "target_module": dependency, "relation": "depends_on"}
            for item in modules
            for dependency in item.dependencies
        ]
        return {"nodes": nodes, "edges": edges, "source": "kernel_module_registry"}


    def review_agent_task(
        self, task_id: str, outcome: str, findings: str = "",
        evidence=None, reviewer: str = "omega", tenant_id: str | None = None,
    ):
        self._require_authority()
        task = self.agent_fleet.store.get_task(task_id, tenant_id=tenant_id)
        if task is None:
            raise KeyError("Agent task not found")
        if task["state"] != "succeeded" and outcome == "accepted":
            raise ValueError("Only a succeeded task can be accepted")
        result = self.context.record_agent_review(
            task_id, task["agent_id"], outcome, findings, evidence, reviewer
        )
        self.kernel.record_event(
            "omega.context.agent_review.recorded",
            {"review_id": result["review_id"], "task_id": task_id,
             "agent_id": task["agent_id"], "outcome": outcome},
            actor_id=reviewer,
        )
        return result

    def list_agent_reviews(
        self, task_id: str | None = None, limit: int = 100,
        tenant_id: str | None = None,
    ):
        self._require_authority()
        if tenant_id is None:
            return self.context.list_agent_reviews(task_id, limit)
        if task_id is not None:
            if self.agent_fleet.store.get_task(
                task_id, tenant_id=tenant_id
            ) is None:
                raise KeyError("Agent task not found")
            return self.context.list_agent_reviews(task_id, limit)
        reviews = []
        for task in self.agent_fleet.store.list_tasks(500, tenant_id=tenant_id):
            reviews.extend(self.context.list_agent_reviews(task["task_id"], limit))
        return reviews[:limit]

    def create_context_conflict(self, subject: str, description: str, severity: str = "medium",
                                source_type: str = "manual", source_id: str = "omega"):
        self._require_authority()
        result = self.context.create_conflict(subject, description, severity, source_type, source_id)
        self.kernel.record_event(
            "omega.context.conflict.created",
            {"conflict_id": result["conflict_id"], "subject": subject,
             "severity": severity, "source_type": source_type},
            actor_id="omega",
        )
        return result

    def list_context_conflicts(self, status: str | None = None, limit: int = 100):
        self._require_authority()
        return self.context.list_conflicts(status, limit)

    def resolve_context_conflict(self, conflict_id: str, resolution: str, status: str = "resolved"):
        self._require_authority()
        result = self.context.resolve_conflict(conflict_id, resolution, status)
        self.kernel.record_event(
            "omega.context.conflict.resolved",
            {"conflict_id": conflict_id, "status": status},
            actor_id="omega",
        )
        return result

    def audit_history(self, limit: int = 100, action: str | None = None,
                      actor: str | None = None, search: str | None = None) -> dict[str, Any]:
        """Return a unified, read-only view over the kernel audit chain and OMEGA history."""
        self._require_authority()
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        audit = self.kernel.list_audit(limit)
        events = self.kernel.list_events(limit)
        decisions = self.context.list_decisions(limit=limit)
        reviews = self.context.list_agent_reviews(limit=limit)
        conflicts = self.context.list_conflicts(limit=limit)

        def matches(row: dict[str, Any], action_filter: str | None,
                    actor_filter: str | None, text_filter: str | None) -> bool:
            if action_filter and action_filter.casefold() not in str(
                row.get("action", row.get("name", row.get("outcome", "")))
            ).casefold():
                return False
            if actor_filter and actor_filter.casefold() not in str(
                row.get("actor_id", row.get("actor", row.get("reviewer", "")))
            ).casefold():
                return False
            if text_filter:
                encoded = __import__("json").dumps(row, ensure_ascii=False, sort_keys=True)
                if text_filter.casefold() not in encoded.casefold():
                    return False
            return True

        return {
            "audit_entries": [row for row in audit if matches(row, action, actor, search)],
            "events": [row for row in events if matches(row, action, actor, search)],
            "decisions": [row for row in decisions if matches(row, None, actor, search)],
            "agent_reviews": [row for row in reviews if matches(row, None, actor, search)],
            "conflicts": [row for row in conflicts if matches(row, None, None, search)],
            "limit": limit,
            "source": "kernel_audit_log_and_omega_context",
        }

    def audit_integrity(self) -> dict[str, Any]:
        """Verify the kernel's append-only hash chain without modifying it."""
        self._require_authority()
        return self.kernel.audit_integrity()

    def evaluate_decision(self, subject: str, options: list[dict[str, Any]], budget=None, actor: str = "operator") -> dict[str, Any]:
        """Rank explicit alternatives, persist the recommendation record, and never execute it."""
        self._require_authority()
        result = self.decision_engine.evaluate(subject, options, budget=budget, actor=actor)
        selected = result["recommended_option_id"] or "needs_human_review"
        evidence = [
            {"option_id": item["option_id"], "evidence_refs": item["evidence_refs"],
             "score": item["score"], "risk": item["risk"]}
            for item in result["ranked_options"]
        ]
        stored = self.context.record_decision(
            subject=f"decision:{subject}",
            decision=selected,
            rationale="Evidence-backed OMEGA evaluation; human decision remains required.",
            evidence=evidence,
            actor=actor,
        )
        self.kernel.record_event(
            "omega.decision.evaluated",
            {"evaluation_id": result["decision_id"], "subject": subject,
             "status": result["status"], "recommended_option_id": result["recommended_option_id"],
             "approval_required": result["approval_required"],
             "stored_decision_id": stored["decision_id"]},
            actor_id=actor,
        )
        result["stored_decision_id"] = stored["decision_id"]
        result["context_conflict"] = stored.get("conflict")
        return result

    def prioritize_tasks(self, tasks: list[dict[str, Any]]) -> dict[str, Any]:
        """Rank operator-supplied work items without dispatching or mutating them."""
        self._require_authority()
        result = self.decision_engine.prioritize_tasks(tasks)
        self.kernel.record_event(
            "omega.tasks.prioritized",
            {"prioritization_id": result["prioritization_id"],
             "task_count": len(result["ranked_tasks"]),
             "recommended_next_task_id": result["recommended_next_task_id"]},
            actor_id="omega",
        )
        return result

    def list_functions(self) -> dict[str, Any]:
        """List the complete OMEGA main-function catalog and linked subfunctions."""
        self._require_authority()
        brain = {
            "parent": dict(self.function_registry.parent),
            "subfunctions": self.function_registry.list_subfunctions(),
            "validation": self.function_registry.validate(),
        }
        decision = {
            "parent": dict(self.decision_function_registry.parent),
            "subfunctions": self.decision_function_registry.list_subfunctions(),
            "validation": self.decision_function_registry.validate(),
        }
        governance = {
            "parent": dict(self.governance_function_registry.parent),
            "groups": self.governance_function_registry.list_groups(),
            "subfunctions": self.governance_function_registry.list_subfunctions(),
            "validation": self.governance_function_registry.validate(),
        }
        execution = {
            "parent": dict(self.execution_function_registry.parent),
            "subfunctions": self.execution_function_registry.list_subfunctions(),
            "validation": self.execution_function_registry.validate(),
        }
        evidence = {
            "parent": dict(self.evidence_function_registry.parent),
            "subfunctions": self.evidence_function_registry.list_subfunctions(),
            "validation": self.evidence_function_registry.validate(),
        }
        groups = [brain, decision, governance, execution, evidence]
        for group in groups:
            group["parent"]["evidence_controller"] = self.evidence_function_registry.parent["function_id"]
        return {
            **brain,
            "main_functions": [group["parent"] for group in groups],
            "function_groups": groups,
            "main_function_count": len(groups),
            "total_subfunction_count": sum(
                group["validation"]["subfunction_count"] for group in groups
            ),
            "all_links_valid": all(group["validation"]["valid"] for group in groups),
        }

    def list_main_functions(self) -> dict[str, Any]:
        """Return all registered OMEGA main functions and their linked subfunctions."""
        self._require_authority()
        catalog = self.list_functions()
        return {
            "main_functions": catalog["main_functions"],
            "function_groups": catalog["function_groups"],
            "main_function_count": catalog["main_function_count"],
            "total_subfunction_count": catalog["total_subfunction_count"],
            "all_links_valid": catalog["all_links_valid"],
        }

    def validate_all_function_links(self) -> dict[str, Any]:
        """Validate parent links for all registered OMEGA main functions."""
        self._require_authority()
        brain = self.function_registry.validate()
        decision = self.decision_function_registry.validate()
        governance = self.governance_function_registry.validate()
        execution = self.execution_function_registry.validate()
        evidence = self.evidence_function_registry.validate()
        validations = [brain, decision, governance, execution, evidence]
        return {
            "valid": all(item["valid"] for item in validations),
            "main_function_count": len(validations),
            "total_subfunction_count": sum(item["subfunction_count"] for item in validations),
            "functions": validations,
        }

    def validate_function_links(self) -> dict[str, Any]:
        """Verify that all 100 registered central-brain subfunctions point to the main function."""
        self._require_authority()
        return self.function_registry.validate()

    def list_subfunction_capabilities(self) -> dict[str, Any]:
        """Return implementation coverage and adapter requirements for all 100 subfunctions."""
        self._require_authority()
        return self.subfunction_runtime.list_capabilities()

    def execute_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Execute one explicitly implemented subfunction and record its evidence."""
        self._require_authority()
        result = self.subfunction_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "central_brain_subfunction.execute",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "completed")),
            details={"executed": result.get("executed", False),
                     "required_adapter": result.get("required_adapter")},
        )
        return result

    def execute_chain(
        self,
        step_payloads: dict[int | str, dict[str, Any]],
        start_sequence: int = 1,
        end_sequence: int = 100,
        stop_on_error: bool = True,
    ) -> dict[str, Any]:
        """Execute an explicitly contracted, ordered PICO–OMEGA subfunction chain."""
        self._require_authority()
        result = self.subfunction_runtime.execute_chain(
            step_payloads,
            start_sequence=start_sequence,
            end_sequence=end_sequence,
            stop_on_error=stop_on_error,
        )
        for step in result.get("results", []):
            function_id = step.get("function_id")
            if not isinstance(function_id, str):
                continue
            payload = step_payloads.get(step.get("sequence"), step_payloads.get(str(step.get("sequence")), {}))
            self.evidence_function_runtime.record_activity(
                function_id, "central_brain_subfunction.chain",
                actor=str(payload.get("actor", "omega")) if isinstance(payload, dict) else "omega",
                outcome=str(step.get("status", "unknown")),
                details={"executed": step.get("executed", False),
                         "chain_status": result.get("status")},
            )
        return result

    def list_decision_functions(self) -> dict[str, Any]:
        """List the second OMEGA main function and its 100 linked subfunctions."""
        self._require_authority()
        return {
            "parent": dict(self.decision_function_registry.parent),
            "subfunctions": self.decision_function_registry.list_subfunctions(),
            "validation": self.decision_function_registry.validate(),
        }

    def list_decision_function_capabilities(self) -> dict[str, Any]:
        self._require_authority()
        return self.decision_function_runtime.list_capabilities()

    def execute_decision_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self._require_authority()
        result = self.decision_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "decision_subfunction.execute",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "completed")),
            details={"result_status": result.get("status"),
                     "execution_authorized": result.get("execution_authorized", False)},
        )
        return result

    def list_governance_functions(self) -> dict[str, Any]:
        """List the third OMEGA main function and its 500 linked subfunctions."""
        self._require_authority()
        return {
            "parent": dict(self.governance_function_registry.parent),
            "groups": self.governance_function_registry.list_groups(),
            "subfunctions": self.governance_function_registry.list_subfunctions(),
            "validation": self.governance_function_registry.validate(),
        }

    def list_governance_function_capabilities(self) -> dict[str, Any]:
        self._require_authority()
        return self.governance_function_runtime.list_capabilities()

    def execute_governance_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self._require_authority()
        result = self.governance_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "governance_subfunction.execute",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "completed")),
            details={"result_status": result.get("status"),
                     "mutation_applied": result.get("mutation_applied", False)},
        )
        return result

    def list_evidence_functions(self) -> dict[str, Any]:
        """List the fifth OMEGA main function and its 100 linked subfunctions."""
        self._require_authority()
        return {
            "parent": dict(self.evidence_function_registry.parent),
            "subfunctions": self.evidence_function_registry.list_subfunctions(),
            "validation": self.evidence_function_registry.validate(),
        }

    def list_evidence_function_capabilities(self):
        self._require_authority()
        return self.evidence_function_runtime.list_capabilities()

    def validate_subfunction_evidence_links(self):
        """Verify that evidence records cover every registered OMEGA subfunction."""
        self._require_authority()
        registries = [
            self.function_registry, self.decision_function_registry,
            self.governance_function_registry, self.execution_function_registry,
            self.evidence_function_registry,
        ]
        expected = {
            item["function_id"]: item["parent_function_id"]
            for registry in registries for item in registry.list_subfunctions()
        }
        records = self.evidence_function_runtime.list_evidence(limit=1000)
        actual = {item["function_id"]: item["parent_function_id"] for item in records}
        missing = sorted(set(expected) - set(actual))
        unexpected = sorted(set(actual) - set(expected))
        mismatched = sorted(
            function_id for function_id in set(expected) & set(actual)
            if expected[function_id] != actual[function_id]
        )
        return {
            "valid": not missing and not unexpected and not mismatched and len(expected) == 900,
            "expected_count": len(expected),
            "evidence_count": len(actual),
            "linked_count": len(set(expected) & set(actual)) - len(mismatched),
            "missing_function_ids": missing,
            "unexpected_function_ids": unexpected,
            "parent_mismatches": mismatched,
            "controller_function_id": self.evidence_function_registry.parent["function_id"],
        }

    def list_subfunction_evidence(self, parent_function_id: str | None = None,
                                  status: str | None = None, limit: int = 500):
        self._require_authority()
        return self.evidence_function_runtime.list_evidence(parent_function_id, status, limit)

    def get_subfunction_evidence(self, function_id: str):
        self._require_authority()
        return self.evidence_function_runtime.get_evidence(function_id)

    def synchronize_subfunction_evidence(self):
        """Register evidence records for all subfunctions across all five OMEGA functions."""
        self._require_authority()
        registries = [
            self.function_registry, self.decision_function_registry,
            self.governance_function_registry, self.execution_function_registry,
            self.evidence_function_registry,
        ]
        result = self.evidence_function_runtime.synchronize(registries)
        self.kernel.record_event("omega.subfunction_evidence.synchronized", result, actor_id="omega")
        return result

    def transition_subfunction_evidence(self, function_id: str, status: str,
                                        actor: str = "omega", note: str = ""):
        self._require_authority()
        result = self.evidence_function_runtime.transition(function_id, status, actor, note)
        self.kernel.record_event(
            "omega.subfunction_evidence.status_changed",
            {"function_id": function_id, "status": status, "note": note[:1000]},
            actor_id=actor,
        )
        return result

    def subfunction_evidence_history(self, function_id: str):
        self._require_authority()
        return self.evidence_function_runtime.store.history(function_id)

    def subfunction_evidence_activity(self, function_id: str, limit: int = 100):
        self._require_authority()
        return self.evidence_function_runtime.list_activity(function_id, limit)

    def list_ai_orchestrator_batch_functions(self) -> dict[str, Any]:
        """List AI Orchestrator main functions 005–008 and their 2,000 subfunctions."""
        self._require_authority()
        return {
            "parents": self.ai_orchestrator_batch_registry.parents,
            "subfunctions": self.ai_orchestrator_batch_registry.list_subfunctions(),
            "validation": self.ai_orchestrator_batch_registry.validate(),
        }

    def execute_ai_orchestrator_batch_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None,
        tenant_id: str = "default",
    ) -> dict[str, Any]:
        """Execute one bounded local operation from AI Orchestrator functions 005–008."""
        self._require_authority()
        result = self.ai_orchestrator_batch_runtime.execute(
            function_id, payload, tenant_id=tenant_id
        )
        self.kernel.record_event(
            "ai_orchestrator.batch_subfunction.executed",
            {"function_id": function_id, "tenant_id": tenant_id,
             "status": result.get("status"), "external_dispatch": False},
            actor_id=str((payload or {}).get("actor", "omega")),
        )
        return result

    def list_execution_functions(self) -> dict[str, Any]:
        """List the fourth OMEGA main function and its 500 linked subfunctions."""
        self._require_authority()
        return {
            "parent": dict(self.execution_function_registry.parent),
            "subfunctions": self.execution_function_registry.list_subfunctions(),
            "validation": self.execution_function_registry.validate(),
        }

    def list_execution_function_capabilities(self) -> dict[str, Any]:
        self._require_authority()
        return self.execution_function_runtime.list_capabilities()

    def execute_execution_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self._require_authority()
        result = self.execution_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "execution_subfunction.execute",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "completed")),
            details={"result_status": result.get("status"),
                     "execution_authorized": result.get("execution_authorized", False),
                     "dispatch_enabled": result.get("result", {}).get("dispatch_enabled", False)},
        )
        return result

    def create_execution_task(
        self, title: str, payload: dict[str, Any] | None = None, actor: str = "omega"
    ) -> dict[str, Any]:
        self._require_authority()
        task = self.execution_function_runtime.tasks.create(title, payload, actor)
        self.kernel.record_event(
            "omega.execution.task.created",
            {"task_id": task["task_id"], "title": task["title"]},
            actor_id=actor,
        )
        return task

    def get_execution_task(self, task_id: str) -> dict[str, Any]:
        self._require_authority()
        task = self.execution_function_runtime.tasks.get(task_id)
        if task is None:
            raise KeyError("Execution task not found")
        return task

    def list_execution_tasks(self, state: str | None = None, limit: int = 100):
        self._require_authority()
        return self.execution_function_runtime.tasks.list(state, limit)

    def transition_execution_task(
        self, task_id: str, state: str, actor: str = "omega", note: str = ""
    ) -> dict[str, Any]:
        self._require_authority()
        task = self.execution_function_runtime.tasks.transition(task_id, state, actor, note)
        self.kernel.record_event(
            "omega.execution.task.transitioned",
            {"task_id": task_id, "state": state, "note": note[:1000]},
            actor_id=actor,
        )
        return task

    def list_approval_cases(self, state: str | None = None, limit: int = 100):
        """List persistent OMEGA approval cases for the authorized control plane."""
        self._require_authority()
        return self.decision_function_runtime.approvals.list(state=state, limit=limit)

    def get_approval_case(self, case_id: str):
        """Retrieve one persistent approval case without exposing credentials."""
        self._require_authority()
        case = self.decision_function_runtime.approvals.get(case_id)
        if case is None:
            raise KeyError("Approval case not found")
        return case

    def plan_objective(self, objective: str) -> dict[str, Any]:
        """Create a reviewable Central Brain plan; never execute its steps."""
        self._require_authority()
        result = self.brain.plan(objective).to_dict()
        self.evidence_function_runtime.record_activity(
            "pico.omega.central_brain.009", "central_brain.plan_objective",
            actor="omega", outcome=result["decision"],
            details={"domain": result["domain"], "risk_level": result["risk_level"],
                     "approval_required": result["approval_required"],
                     "execution_authorized": False},
        )
        return result

    async def submit_agent_task(
        self, task_id: str, agent_id: str, objective: str,
        tenant_id: str = "system",
    ):
        """Submit a durable specialist task within one tenant."""
        self._require_authority()
        return await self.agent_fleet.submit(
            task_id, agent_id, objective, tenant_id=tenant_id
        )

    async def run_agent_tasks(self, tenant_id: str | None = None):
        """Run only specialist tasks belonging to the selected tenant."""
        self._require_authority()
        if self.agent_fleet.status(tenant_id=tenant_id)["configured_handler_count"] == 0:
            raise RuntimeError("No explicitly configured agent runtime handlers are available")
        missing_handlers = self.agent_fleet.queued_agents_without_handlers(
            tenant_id=tenant_id
        )
        if missing_handlers:
            raise RuntimeError(
                "Queued tasks have no configured handlers for: " + ", ".join(missing_handlers)
            )
        completed = await self.agent_fleet.run_pending(tenant_id=tenant_id)
        self.kernel.record_event(
            "omega.agent_fleet.batch_finished",
            {"tenant_id": tenant_id, "processed_count": len(completed),
             "states": [item.state.value for item in completed]},
            actor_id="omega",
        )
        return completed

    def list_agent_tasks(self, tenant_id: str | None = None):
        """Return persisted specialist task state for one tenant."""
        self._require_authority()
        return self.agent_fleet.store.list_tasks(500, tenant_id=tenant_id)

    def create_agent_workflow(self, objective: str, max_attempts: int = 3, tenant_id: str = "system"):
        self._require_authority()
        return self.coordination.create_workflow(objective, max_attempts, tenant_id=tenant_id)

    def _require_workflow_tenant(self, workflow_id: str, tenant_id: str | None) -> None:
        if tenant_id is None:
            return
        workflow = self.coordination.get_workflow(workflow_id, tenant_id=tenant_id)
        if workflow is None:
            raise KeyError("Workflow not found")

    def get_agent_workflow(self, workflow_id: str, tenant_id: str | None = None):
        self._require_authority()
        workflow = self.coordination.get_workflow(workflow_id, tenant_id=tenant_id)
        if workflow is None:
            raise KeyError("Workflow not found")
        return workflow

    def list_agent_workflows(self, limit: int = 100, tenant_id: str | None = None):
        self._require_authority()
        return self.coordination.list_workflows(limit, tenant_id=tenant_id)

    def approve_agent_workflow(self, workflow_id: str, approved_by: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.approve_workflow(
            workflow_id, approved_by, tenant_id=tenant_id
        )

    async def dispatch_agent_workflow(self, workflow_id: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return await self.coordination.dispatch_ready(
            workflow_id, tenant_id=tenant_id
        )

    def reconcile_agent_workflow(self, workflow_id: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.reconcile(workflow_id, tenant_id=tenant_id)

    def retry_agent_workflow_step(self, workflow_id: str, step_id: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.retry_step(
            workflow_id, step_id, tenant_id=tenant_id
        )

    def review_agent_workflow_step(
        self, workflow_id: str, step_id: str, outcome: str,
        findings: str = "", reviewer: str = "operator",
        tenant_id: str | None = None,
    ):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.review_step(
            workflow_id, step_id, outcome, findings, reviewer,
            tenant_id=tenant_id,
        )

    def pause_agent_workflow(
        self, workflow_id: str, description: str, severity: str = "high",
        tenant_id: str | None = None,
    ):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.pause_for_conflict(
            workflow_id, description, severity, tenant_id=tenant_id
        )

    def resume_agent_workflow(self, workflow_id: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.resume_workflow(
            workflow_id, tenant_id=tenant_id
        )

    def cancel_agent_workflow(self, workflow_id: str, tenant_id: str | None = None):
        self._require_authority()
        self._require_workflow_tenant(workflow_id, tenant_id)
        return self.coordination.cancel_workflow(
            workflow_id, tenant_id=tenant_id
        )

    def status(self, tenant_id: str | None = None) -> dict[str, Any]:
        """Return operational state, optionally scoped to one tenant."""
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

        health = self.kernel.health.report()
        modules = self.kernel.list_modules()
        services = {
            name: {
                "initialized": service is not None,
                "implementation": type(service).__name__ if service is not None else None,
            }
            for name, service in sorted(self._services.items())
        }
        return {
            "authority": {
                "module_id": self.module_id,
                "version": self.version,
                "state": authority.state.value,
            },
            "health": health,
            "central_brain": {
                "version": self.brain.version,
                "mode": "deterministic_policy_planner_and_decision_evaluator",
                "execution_enabled": False,
                "decision_engine": {"version": self.decision_engine.version, "execution_enabled": False},
            },
            "context_intelligence": (
                self.context.summary()
                if tenant_id is None
                else {"available": False, "reason": "tenant_scoped_context_summary_unavailable"}
            ),
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                }
                for item in modules
            ],
            "module_count": len(modules),
            "enabled_count": sum(item.state is ModuleState.ENABLED for item in modules),
            "readiness": "development",
            "production_ready": False,
            "module_execution_mode": "declarative_metadata_only",
            "services": services,
            "agent_fleet": self.agent_fleet.status(tenant_id=tenant_id),
            "agent_coordination": self.coordination.status(tenant_id=tenant_id),
            "agent_count": len(self.agent_fleet.status(tenant_id=tenant_id)["agents"]),
            "external_components": list_pinned_components(),
            "external_component_count": len(list_pinned_components()),
            "service_count": len(services),
            "initialized_service_count": sum(
                1 for service in services.values() if service["initialized"]
            ),
        }

    def bind_services(self, services: dict[str, object]) -> None:
        """Register references to already constructed app services for visibility.

        This records service presence only. It does not start, execute, or certify
        the health of the referenced services.
        """
        self._require_authority()
        if not isinstance(services, dict):
            raise TypeError("services must be a mapping")
        normalized: dict[str, object] = {}
        for name, service in services.items():
            if not isinstance(name, str) or not name or not name.replace("_", "").isalnum():
                raise ValueError("service names must be non-empty alphanumeric identifiers")
            if service is None:
                raise ValueError(f"service {name!r} is not initialized")
            normalized[name] = service
        self._services = normalized

    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ):
        """Register declarative module metadata under OMEGA authority."""
        self._require_authority()
        return self.kernel.register_module(module_id, version, dependencies)

    @_serialized_omega_mutation
    def register_plugin(self, manifest):
        """Register declarative plugin metadata and audit it in one transaction."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is None:
            raise RuntimeError("Plugin Engine is not bound to OMEGA")
        registered = plugin_engine.register(manifest)
        entry = self.kernel.registry.get(registered.plugin_id)
        event = Event("kernel.plugin.registered", {"plugin_id": registered.plugin_id})
        try:
            committed = self.kernel.commit_lifecycle_mutation(
                event,
                ("register_plugin", registered.plugin_id, registered.version,
                 registered.description, registered.permissions,
                 entry.state.value, entry.dependencies),
                actor_id="omega",
            )
        except Exception:
            plugin_engine.unregister(registered.plugin_id)
            raise
        if committed:
            self.kernel.publish_committed_event(event, committed=committed)
        return registered

    @_serialized_omega_mutation
    def unregister_module(self, module_id: str):
        """Remove a plugin and its grants/manifests with one audited commit."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            entry = self.kernel.registry.get(module_id)
            grants = self.kernel.policy.list_grants(module_id).get(module_id, [])
            manifest = plugin_engine.unregister(module_id)
            event = Event("kernel.plugin.unregistered", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("delete_plugin", module_id), actor_id="omega"
                )
            except Exception:
                self.kernel.registry.register(
                    ModuleDescriptor(module_id, entry.version, entry.dependencies),
                    dependencies=entry.dependencies,
                )
                if entry.state is not ModuleState.REGISTERED:
                    self.kernel.registry.restore(module_id, entry.state)
                plugin_engine.restore_manifest(manifest)
                for capability in grants:
                    self.kernel.policy.grant(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.unregister_module(module_id)

    @_serialized_omega_mutation
    def enable_module(self, module_id: str):
        """Enable a plugin under OMEGA and commit its state with the audit event."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            previous = self.kernel.registry.get(module_id)
            entry = plugin_engine.enable(module_id)
            event = Event("kernel.plugin.enabled", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event,
                    ("save_module", entry.module_id, entry.version,
                     entry.state.value, entry.dependencies),
                    actor_id="omega",
                )
            except Exception:
                self.kernel.registry.restore(module_id, previous.state)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.enable_module(module_id)

    @_serialized_omega_mutation
    def disable_module(self, module_id: str):
        """Disable a plugin under OMEGA and commit its state with the audit event."""
        self._require_authority()
        self._reject_self_control(module_id)
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            previous = self.kernel.registry.get(module_id)
            entry = plugin_engine.disable(module_id)
            event = Event("kernel.plugin.disabled", {"plugin_id": module_id})
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event,
                    ("save_module", entry.module_id, entry.version,
                     entry.state.value, entry.dependencies),
                    actor_id="omega",
                )
            except Exception:
                self.kernel.registry.restore(module_id, previous.state)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return entry
        return self.kernel.disable_module(module_id)

    @_serialized_omega_mutation
    def grant_capability(self, module_id: str, capability: str) -> bool:
        """Grant a declared plugin permission through an atomic OMEGA commit."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = not self.kernel.policy.is_allowed(module_id, capability)
            if not changed:
                return False
            plugin_engine.grant_permission(module_id, capability)
            event = Event(
                "kernel.capability.granted",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("save_grant", module_id, capability), actor_id="omega"
                )
            except Exception:
                plugin_engine.revoke_permission(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return True
        return self.kernel.grant_capability(module_id, capability)

    @_serialized_omega_mutation
    def revoke_capability(self, module_id: str, capability: str) -> bool:
        """Revoke a plugin permission through an atomic OMEGA commit."""
        self._require_authority()
        plugin_engine = self._services.get("plugin_engine")
        if plugin_engine is not None and plugin_engine.get(module_id) is not None:
            changed = plugin_engine.revoke_permission(module_id, capability)
            if not changed:
                return False
            event = Event(
                "kernel.capability.revoked",
                {"module_id": module_id, "capability": capability},
            )
            try:
                committed = self.kernel.commit_lifecycle_mutation(
                    event, ("delete_grant", module_id, capability), actor_id="omega"
                )
            except Exception:
                plugin_engine.grant_permission(module_id, capability)
                raise
            if committed:
                self.kernel.publish_committed_event(event, committed=committed)
            return True
        return self.kernel.revoke_capability(module_id, capability)

    def _require_authority(self) -> None:
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

    def _reject_self_control(self, module_id: str) -> None:
        if module_id == self.module_id:
            raise ValueError("OMEGA cannot disable or reconfigure its own control authority")
