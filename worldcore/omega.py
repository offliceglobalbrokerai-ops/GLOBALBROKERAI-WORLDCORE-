"""OMEGA supervisory control plane for WORLDCORE module lifecycle."""

from __future__ import annotations

from functools import wraps
from datetime import datetime, timezone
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
from worldcore.omega_evidence_function import OmegaEvidenceFunctionRuntime
from worldcore.omega_evidence_function_registry import OmegaEvidenceFunctionRegistry
from worldcore.omega_intelligence_function import OmegaIntelligenceFunctionRuntime
from worldcore.omega_intelligence_function_registry import OmegaIntelligenceFunctionRegistry
from worldcore.omega_main_function_registry import OmegaMainFunctionRegistry
from worldcore.omega_workforce_function_registry import OmegaWorkforceFunctionRegistry
from worldcore.omega_workforce_function import OmegaWorkforceFunctionRuntime
from worldcore.omega_resource_function_registry import OmegaResourceFunctionRegistry
from worldcore.omega_resource_function import OmegaResourceFunctionRuntime
from worldcore.omega_integration_function_registry import OmegaIntegrationFunctionRegistry
from worldcore.omega_integration_function import OmegaIntegrationFunctionRuntime
from worldcore.omega_external_connectors import OmegaExternalConnectorTransport
from worldcore.omega_predictive_function_registry import OmegaPredictiveFunctionRegistry
from worldcore.omega_predictive_function import OmegaPredictiveFunctionRuntime
from worldcore.omega_service_bindings import build_native_service_bindings
from worldcore.omega_value_engine import OmegaValueEngine, ValueCase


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

    _LAZY_SERVICE_ATTRIBUTES = frozenset({
        "brain", "value_engine", "function_registry", "decision_engine",
        "decision_function_registry", "governance_function_registry",
        "execution_function_registry", "evidence_function_registry",
        "intelligence_function_registry", "workforce_function_registry",
        "resource_function_registry", "integration_function_registry",
        "predictive_function_registry", "predictive_function_runtime",
        "main_function_registry", "context", "agent_fleet", "coordination",
        "subfunction_runtime", "decision_function_runtime",
        "governance_function_runtime", "execution_function_runtime",
        "evidence_function_runtime", "intelligence_function_runtime",
        "workforce_function_runtime", "resource_function_runtime",
        "integration_function_runtime", "external_connector_transport",
    })

    _SERVICE_ATTRIBUTE_GROUPS = {
        **{name: "catalog" for name in (
            "brain", "value_engine", "function_registry", "decision_engine",
            "decision_function_registry", "governance_function_registry",
            "execution_function_registry", "evidence_function_registry",
            "intelligence_function_registry", "workforce_function_registry",
            "resource_function_registry", "integration_function_registry",
            "predictive_function_registry", "predictive_function_runtime",
            "main_function_registry",
        )},
        "context": "context",
        "agent_fleet": "agents",
        "coordination": "agents",
        **{name: "runtimes" for name in (
            "subfunction_runtime", "decision_function_runtime",
            "governance_function_runtime", "execution_function_runtime",
            "evidence_function_runtime", "intelligence_function_runtime",
            "workforce_function_runtime", "resource_function_runtime",
            "integration_function_runtime", "external_connector_transport",
        )},
    }

    def __init__(self, kernel: Kernel) -> None:
        self.kernel = kernel
        self._services: dict[str, object] = {}
        self._services_initialized = False
        self._initialized_service_groups: set[str] = set()
        from threading import RLock
        self._services_initialization_lock = RLock()
        current = kernel.registry.get(self.module_id)
        if current is None:
            current = kernel.register_module(self.module_id, self.version)
        if current.state is not ModuleState.ENABLED:
            kernel.enable_module(self.module_id)

    def __getattr__(self, name: str):
        if name not in self._LAZY_SERVICE_ATTRIBUTES:
            raise AttributeError(f"{type(self).__name__!s} has no attribute {name!r}")
        group = self._SERVICE_ATTRIBUTE_GROUPS[name]
        self._initialize_service_group(group)
        try:
            return object.__getattribute__(self, name)
        except AttributeError as exc:
            raise AttributeError(f"Lazy OMEGA service {name!r} was not initialized") from exc

    def _initialize_service_group(self, group: str) -> None:
        """Initialize only the requested service layer and its declared dependencies."""
        if group in self._initialized_service_groups:
            return
        with self._services_initialization_lock:
            if group in self._initialized_service_groups:
                return

            if group == "catalog":
                self.brain = OmegaCentralBrain()
                self.value_engine = OmegaValueEngine()
                self.function_registry = OmegaFunctionRegistry()
                self.decision_engine = OmegaDecisionEngine()
                self.decision_function_registry = OmegaDecisionFunctionRegistry()
                self.governance_function_registry = OmegaGovernanceFunctionRegistry()
                self.execution_function_registry = OmegaExecutionFunctionRegistry()
                self.evidence_function_registry = OmegaEvidenceFunctionRegistry()
                self.intelligence_function_registry = OmegaIntelligenceFunctionRegistry()
                self.workforce_function_registry = OmegaWorkforceFunctionRegistry()
                self.resource_function_registry = OmegaResourceFunctionRegistry()
                self.integration_function_registry = OmegaIntegrationFunctionRegistry()
                self.predictive_function_registry = OmegaPredictiveFunctionRegistry()
                self.predictive_function_runtime = OmegaPredictiveFunctionRuntime(self)
                self.main_function_registry = OmegaMainFunctionRegistry([
                    self.function_registry,
                    self.decision_function_registry,
                    self.governance_function_registry,
                    self.execution_function_registry,
                    self.evidence_function_registry,
                    self.intelligence_function_registry,
                    self.workforce_function_registry,
                    self.resource_function_registry,
                    self.integration_function_registry,
                    self.predictive_function_registry,
                ])

            elif group == "context":
                self.context = OmegaContextStore(self.kernel.store.database_path)

            elif group == "agents":
                self._initialize_service_group("catalog")
                self._initialize_service_group("context")
                kernel = self.kernel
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

            elif group == "runtimes":
                self._initialize_service_group("catalog")
                self.subfunction_runtime = OmegaSubfunctionRuntime(self)
                self.decision_function_runtime = OmegaDecisionFunctionRuntime(self)
                self.governance_function_runtime = OmegaGovernanceFunctionRuntime(self)
                self.execution_function_runtime = OmegaExecutionFunctionRuntime(self)
                self.evidence_function_runtime = OmegaEvidenceFunctionRuntime(self)
                self.intelligence_function_runtime = OmegaIntelligenceFunctionRuntime(self)
                self.workforce_function_runtime = OmegaWorkforceFunctionRuntime(self)
                self.resource_function_runtime = OmegaResourceFunctionRuntime(self)
                self.integration_function_runtime = OmegaIntegrationFunctionRuntime(self)
                self.external_connector_transport = OmegaExternalConnectorTransport()
                self.evidence_function_runtime.synchronize([
                    self.function_registry,
                    self.decision_function_registry,
                    self.governance_function_registry,
                    self.execution_function_registry,
                    self.evidence_function_registry,
                    self.intelligence_function_registry,
                    self.workforce_function_registry,
                    self.resource_function_registry,
                    self.integration_function_registry,
                    self.predictive_function_registry,
                ])
                native_services = build_native_service_bindings(self)
                native_services.update(self._services)
                self._services = native_services

            else:
                raise ValueError(f"Unknown OMEGA service group: {group}")

            self._initialized_service_groups.add(group)
            self._services_initialized = (
                self._initialized_service_groups == {"catalog", "context", "agents", "runtimes"}
            )

    def _initialize_services(self) -> None:
        """Compatibility entry point for callers that explicitly require every service."""
        for group in ("catalog", "context", "agents", "runtimes"):
            self._initialize_service_group(group)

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


    def review_agent_task(self, task_id: str, outcome: str, findings: str = "", evidence=None, reviewer: str = "omega"):
        self._require_authority()
        task = self.agent_fleet.store.get_task(task_id)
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

    def list_agent_reviews(self, task_id: str | None = None, limit: int = 100):
        self._require_authority()
        return self.context.list_agent_reviews(task_id, limit)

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

    def evaluate_customer_value(self, case: ValueCase) -> dict[str, Any]:
        """Calculate customer-specific pilot value without executing business actions."""
        self._require_authority()
        return self.value_engine.evaluate(case)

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
        """List the OMEGA control root, ten first-class main functions and 1,000 subfunctions."""
        self._require_authority()
        main_functions = self.main_function_registry.list_main_functions()
        groups = []
        for registry in self.main_function_registry.registries:
            parent = dict(registry.parent)
            parent["kind"] = "main_function"
            parent["evidence_controller"] = self.evidence_function_registry.parent["function_id"]
            groups.append({
                "parent": parent,
                "subfunctions": registry.list_subfunctions(),
                "validation": registry.validate(),
            })
        graph_validation = self.main_function_registry.validate()
        root = self.main_function_registry.list_root_functions()[0]
        all_subfunctions = self.main_function_registry.list_subfunctions()
        return {
            "parent": root,
            "root_function": root,
            "main_functions": main_functions,
            "subfunctions": all_subfunctions,
            "validation": graph_validation,
            "function_groups": groups,
            "root_function_count": 1,
            "main_function_count": len(main_functions),
            "internal_domain_count": len(main_functions),
            "total_subfunction_count": graph_validation["subfunction_count"],
            "all_links_valid": graph_validation["valid"],
            "dependency_count": graph_validation["dependency_count"],
        }

    def list_main_functions(self) -> dict[str, Any]:
        """Return the supervisory root and all ten separately named main functions."""
        self._require_authority()
        catalog = self.list_functions()
        return {
            "root_function": catalog["root_function"],
            "main_functions": catalog["main_functions"],
            "root_function_count": catalog["root_function_count"],
            "main_function_count": catalog["main_function_count"],
            "total_subfunction_count": catalog["total_subfunction_count"],
            "all_links_valid": catalog["all_links_valid"],
        }

    def validate_all_function_links(self) -> dict[str, Any]:
        """Validate all 1000 subfunctions under the single OMEGA root."""
        self._require_authority()
        graph = self.main_function_registry.validate()
        validations = [registry.validate() for registry in self.main_function_registry.registries]
        return {**graph, "functions": validations}

    def list_intelligence_functions(self) -> dict[str, Any]:
        """List function 006 and its 100 registered intelligence capabilities."""
        self._require_authority()
        return {
            "parent": dict(self.intelligence_function_registry.parent),
            "subfunctions": self.intelligence_function_registry.list_subfunctions(),
            "validation": self.intelligence_function_registry.validate(),
            "capabilities": self.intelligence_function_runtime.list_capabilities(),
        }

    def execute_intelligence_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Request a registered intelligence capability; mutations remain disabled."""
        self._require_authority()
        result = self.intelligence_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "intelligence_subfunction.request",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "adapter_required")),
            details={"executed": result.get("executed", False),
                     "mutation_applied": result.get("mutation_applied", False)},
        )
        return result

    def list_workforce_functions(self) -> dict[str, Any]:
        """List function 007 and its 100 registered workforce capabilities."""
        self._require_authority()
        return {
            "parent": dict(self.workforce_function_registry.parent),
            "subfunctions": self.workforce_function_registry.list_subfunctions(),
            "validation": self.workforce_function_registry.validate(),
            "capabilities": self.workforce_function_runtime.list_capabilities(),
        }

    def execute_workforce_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Run a read-only workforce capability; agent dispatch remains disabled."""
        self._require_authority()
        result = self.workforce_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "workforce_subfunction.request",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "failed")),
            details={"executed": result.get("executed", False),
                     "mutation_applied": result.get("mutation_applied", False)},
        )
        self.kernel.record_event(
            "omega.workforce.subfunction.executed",
            {"function_id": function_id, "mutation_applied": False},
            actor_id=str((payload or {}).get("actor", "omega"))[:120],
        )
        return result

    def validate_function_links(self) -> dict[str, Any]:
        """Verify that all 100 registered subfunctions point to the main function."""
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

    def execute_main_function_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Dispatch any of the 1,000 registered subfunctions through its native runtime."""
        self._require_authority()
        if not isinstance(function_id, str) or not function_id:
            raise ValueError("function_id must be non-empty text")
        item = next(
            (entry for entry in self.main_function_registry.list_subfunctions()
             if entry["function_id"] == function_id),
            None,
        )
        if item is None:
            raise KeyError("Unknown OMEGA main-function subfunction")
        dispatch = {
            self.function_registry.parent["function_id"]: self.execute_subfunction,
            self.decision_function_registry.parent["function_id"]: self.execute_decision_subfunction,
            self.governance_function_registry.parent["function_id"]: self.execute_governance_subfunction,
            self.execution_function_registry.parent["function_id"]: self.execute_execution_subfunction,
            self.evidence_function_registry.parent["function_id"]: self.evidence_function_runtime.execute,
            self.intelligence_function_registry.parent["function_id"]: self.execute_intelligence_subfunction,
            self.workforce_function_registry.parent["function_id"]: self.execute_workforce_subfunction,
            self.resource_function_registry.parent["function_id"]: self.execute_resource_subfunction,
            self.integration_function_registry.parent["function_id"]: self.execute_integration_subfunction,
            self.predictive_function_registry.parent["function_id"]: self.execute_predictive_subfunction,
        }
        handler = dispatch.get(item["domain_function_id"])
        if handler is None:
            raise RuntimeError("OMEGA subfunction has no registered native runtime")
        return handler(function_id, payload)

    def execute_main_function_chain(
        self,
        steps: list[dict[str, Any]],
        stop_on_error: bool = True,
    ) -> dict[str, Any]:
        """Run an explicit, bounded sequence across the ten OMEGA main functions."""
        self._require_authority()
        if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
            raise ValueError("steps must contain between 1 and 100 entries")
        if not isinstance(stop_on_error, bool):
            raise TypeError("stop_on_error must be a boolean")
        results = []
        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict) or set(step) - {"function_id", "payload"}:
                raise ValueError("each step may contain only function_id and payload")
            function_id = step.get("function_id")
            payload = step.get("payload", {})
            if not isinstance(function_id, str) or not isinstance(payload, dict):
                raise ValueError("each step requires a function_id and object payload")
            try:
                result = self.execute_main_function_subfunction(function_id, payload)
                results.append({
                    "index": index,
                    "function_id": function_id,
                    "status": result.get("status", "completed"),
                    "result": result,
                })
            except Exception as exc:
                results.append({
                    "index": index,
                    "function_id": function_id,
                    "status": "failed",
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                })
                if stop_on_error:
                    break
        failed = sum(item["status"] == "failed" for item in results)
        completed = len(results) - failed
        status = "failed" if failed and completed == 0 else "partial" if failed else "completed"
        summary = {
            "status": status,
            "requested_count": len(steps),
            "processed_count": len(results),
            "completed_count": completed,
            "failed_count": failed,
            "stopped_on_error": bool(failed and stop_on_error),
            "production_autonomy_enabled": False,
            "results": results,
        }
        self.kernel.record_event(
            "omega.main_function_chain.completed",
            {
                "status": status,
                "requested_count": len(steps),
                "processed_count": len(results),
                "completed_count": completed,
                "failed_count": failed,
                "function_ids": [item.get("function_id") for item in results],
            },
            actor_id="omega",
        )
        return summary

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
        """List the third OMEGA main function and its 100 linked subfunctions."""
        self._require_authority()
        return {
            "parent": dict(self.governance_function_registry.parent),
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
            self.evidence_function_registry, self.intelligence_function_registry,
            self.workforce_function_registry, self.resource_function_registry,
            self.integration_function_registry,
            self.predictive_function_registry,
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
            "valid": not missing and not unexpected and not mismatched and len(expected) == 1000,
            "expected_count": len(expected),
            "evidence_count": len(actual),
            "linked_count": len(set(expected) & set(actual)) - len(mismatched),
            "missing_function_ids": missing,
            "unexpected_function_ids": unexpected,
            "parent_mismatches": mismatched,
            "controller_function_id": self.evidence_function_registry.parent["function_id"],
        }

    def list_subfunction_evidence(self, parent_function_id: str | None = None,
                                  status: str | None = None, limit: int = 1000):
        self._require_authority()
        return self.evidence_function_runtime.list_evidence(parent_function_id, status, limit)

    def get_subfunction_evidence(self, function_id: str):
        self._require_authority()
        return self.evidence_function_runtime.get_evidence(function_id)

    def synchronize_subfunction_evidence(self):
        """Register evidence records for all subfunctions across all ten OMEGA functions."""
        self._require_authority()
        registries = [
            self.function_registry, self.decision_function_registry,
            self.governance_function_registry, self.execution_function_registry,
            self.evidence_function_registry, self.intelligence_function_registry,
            self.workforce_function_registry, self.resource_function_registry,
            self.integration_function_registry,
            self.predictive_function_registry,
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

    def list_execution_functions(self) -> dict[str, Any]:
        """List the fourth OMEGA main function and its 100 linked subfunctions."""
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
        self, task_id: str, agent_id: str, objective: str
    ):
        """Submit a durable specialist task under OMEGA authority."""
        self._require_authority()
        return await self.agent_fleet.submit(task_id, agent_id, objective)

    async def run_agent_tasks(self):
        """Run queued specialist tasks using only explicitly registered handlers."""
        self._require_authority()
        if self.agent_fleet.status()["configured_handler_count"] == 0:
            raise RuntimeError("No explicitly configured agent runtime handlers are available")
        missing_handlers = self.agent_fleet.queued_agents_without_handlers()
        if missing_handlers:
            raise RuntimeError(
                "Queued tasks have no configured handlers for: " + ", ".join(missing_handlers)
            )
        completed = await self.agent_fleet.run_pending()
        self.kernel.record_event(
            "omega.agent_fleet.batch_finished",
            {"processed_count": len(completed),
             "states": [item.state.value for item in completed]},
            actor_id="omega",
        )
        return completed

    def list_agent_tasks(self):
        """Return persisted specialist task state without exposing claim tokens."""
        self._require_authority()
        return self.agent_fleet.store.list_tasks(500)

    def create_agent_workflow(self, objective: str, max_attempts: int = 3):
        self._require_authority()
        return self.coordination.create_workflow(objective, max_attempts)

    def get_agent_workflow(self, workflow_id: str):
        self._require_authority()
        return self.coordination.get_workflow(workflow_id)

    def list_agent_workflows(self, limit: int = 100):
        self._require_authority()
        return self.coordination.list_workflows(limit)

    def approve_agent_workflow(self, workflow_id: str, approved_by: str):
        self._require_authority()
        return self.coordination.approve_workflow(workflow_id, approved_by)

    async def dispatch_agent_workflow(self, workflow_id: str):
        self._require_authority()
        return await self.coordination.dispatch_ready(workflow_id)

    def reconcile_agent_workflow(self, workflow_id: str):
        self._require_authority()
        return self.coordination.reconcile(workflow_id)

    def retry_agent_workflow_step(self, workflow_id: str, step_id: str):
        self._require_authority()
        return self.coordination.retry_step(workflow_id, step_id)

    def review_agent_workflow_step(
        self, workflow_id: str, step_id: str, outcome: str,
        findings: str = "", reviewer: str = "operator",
    ):
        self._require_authority()
        return self.coordination.review_step(
            workflow_id, step_id, outcome, findings, reviewer
        )

    def pause_agent_workflow(self, workflow_id: str, description: str, severity: str = "high"):
        self._require_authority()
        return self.coordination.pause_for_conflict(workflow_id, description, severity)

    def resume_agent_workflow(self, workflow_id: str):
        self._require_authority()
        return self.coordination.resume_workflow(workflow_id)

    def cancel_agent_workflow(self, workflow_id: str):
        self._require_authority()
        return self.coordination.cancel_workflow(workflow_id)

    def list_resource_functions(self) -> dict[str, Any]:
        """List function 008 and its 100 registered infrastructure capabilities."""
        self._require_authority()
        return {
            "parent": dict(self.resource_function_registry.parent),
            "subfunctions": self.resource_function_registry.list_subfunctions(),
            "validation": self.resource_function_registry.validate(),
            "capabilities": self.resource_function_runtime.list_capabilities(),
        }

    def list_predictive_functions(self) -> dict[str, Any]:
        """List function 010 and its 100 predictive coordination capabilities."""
        self._require_authority()
        return {
            "parent": dict(self.predictive_function_registry.parent),
            "subfunctions": self.predictive_function_registry.list_subfunctions(),
            "validation": self.predictive_function_registry.validate(),
            "runtime_status": "native_local_read_only",
            "runtime_connected": True,
            "capabilities": self.predictive_function_runtime.list_capabilities(),
        }

    def execute_predictive_subfunction(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run one native OMEGA 010 analysis capability without production mutations."""
        self._require_authority()
        result = self.predictive_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "predictive_subfunction.request",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "failed")),
            details={"executed": result.get("executed", False),
                     "mutation_applied": result.get("mutation_applied", False),
                     "sequence": result.get("sequence")},
        )
        return result

    def execute_predictive_chain(self, payloads: dict[int | str, dict[str, Any]]) -> dict[str, Any]:
        """Execute explicitly supplied OMEGA 010 steps in ascending sequence order."""
        self._require_authority()
        result = self.predictive_function_runtime.execute_chain(payloads)
        for item in result["results"]:
            self.evidence_function_runtime.record_activity(
                item["function_id"], "predictive_subfunction.chain_request",
                actor="omega", outcome=item.get("status", "failed"),
                details={"executed": item.get("executed", False),
                         "mutation_applied": item.get("mutation_applied", False)},
            )
        return result
    def list_integration_functions(self) -> dict[str, Any]:
        """List function 009, local contracts and configured external connectors."""
        self._require_authority()
        connectors = self.list_external_connectors()
        return {
            "parent": dict(self.integration_function_registry.parent),
            "subfunctions": self.integration_function_registry.list_subfunctions(),
            "validation": self.integration_function_registry.validate(),
            "runtime_status": "native_local_contract_runtime",
            "runtime_connected": self.integration_function_runtime.validate_coverage()["valid"],
            "external_transport_available": True,
            "external_transport_enabled": connectors["ready_count"] > 0,
            "capabilities": self.integration_function_runtime.list_capabilities(),
            "external_connectors": connectors,
        }

    def list_external_connectors(self) -> dict[str, Any]:
        """List externally configured connectors without exposing credentials."""
        self._require_authority()
        return self.external_connector_transport.list_connectors()

    def create_external_connector_approval(
        self, connector_id: str, method: str, path: str,
        payload: dict[str, Any] | list[Any] | None,
        query: dict[str, str | int | float | bool] | None,
        expires_at: str, requested_by: str = "operator",
    ) -> dict[str, Any]:
        """Create a pending approval bound to the exact external request body."""
        self._require_authority()
        normalized_method = str(method).upper()
        if normalized_method not in {"POST", "PUT", "PATCH", "DELETE"}:
            raise ValueError("Only external write methods can create approval cases")
        if not isinstance(path, str) or not path.startswith("/"):
            raise ValueError("path must be an absolute path under the configured connector")
        scope = f"external_connector:{connector_id}:{normalized_method}:{path}"
        fingerprint = self.external_connector_transport.request_fingerprint(payload, query)
        function_id = self.decision_function_registry.parent["function_id"] + ".066"
        return self.execute_decision_subfunction(
            function_id,
            {
                "subject": f"External connector {connector_id} {normalized_method} {path}",
                "connector_id": connector_id, "method": normalized_method,
                "path": path, "approval_scope": scope,
                "request_fingerprint": fingerprint,
                "requested_by": str(requested_by)[:120],
                "expires_at": expires_at,
            },
        )

    def call_external_connector(
        self, connector_id: str, method: str, path: str,
        payload: dict[str, Any] | list[Any] | None = None,
        query: dict[str, str | int | float | bool] | None = None,
        approved: bool = False, approval_reference: str | None = None,
        actor: str = "omega",
    ) -> dict[str, Any]:
        """Call a host-configured HTTPS connector with OMEGA approval for writes."""
        self._require_authority()
        safe_actor = str(actor)[:120]
        safe_path = str(path)[:300]
        normalized_method = str(method).upper()

        def deny_external_write(reason: str) -> None:
            self.evidence_function_runtime.record_activity(
                self.integration_function_registry.parent["function_id"] + ".080",
                "external_connector.request", actor=safe_actor, outcome="blocked",
                details={
                    "connector_id": str(connector_id)[:80],
                    "method": normalized_method[:10], "path": safe_path,
                    "reason": reason[:200], "secret_values_exposed": False,
                },
            )
            self.kernel.record_event(
                "omega.integration.external_connector.blocked",
                {
                    "connector_id": str(connector_id)[:80],
                    "method": normalized_method[:10], "path": safe_path,
                    "reason": reason[:200], "sensitive_material_exposed": False,
                },
                actor_id=safe_actor,
            )
            raise PermissionError(reason)

        approval_case = None
        if normalized_method != "GET":
            if approved is not True or not isinstance(approval_reference, str):
                deny_external_write("External write requires an OMEGA approval case")
            approval_case = self.decision_function_runtime.approvals.get(approval_reference)
            required_scope = (
                f"external_connector:{connector_id}:{normalized_method}:{path}"
            )
            case_payload = approval_case.get("payload", {}) if approval_case else {}
            expected_fingerprint = self.external_connector_transport.request_fingerprint(
                payload, query
            )
            if (
                approval_case is None
                or approval_case.get("state") != "approved"
                or approval_case.get("approval_scope") != required_scope
                or not approval_case.get("approver_id")
                or case_payload.get("connector_id") != connector_id
                or case_payload.get("method") != normalized_method
                or case_payload.get("path") != path
                or case_payload.get("request_fingerprint") != expected_fingerprint
            ):
                deny_external_write(
                    "External write requires an approved OMEGA case with an exact connector scope"
                )
            expires_at = approval_case.get("expires_at")
            if expires_at and datetime.fromisoformat(
                expires_at.replace("Z", "+00:00")
            ) <= datetime.now(timezone.utc):
                deny_external_write("External connector approval has expired")
        try:
            result = self.external_connector_transport.call(
                connector_id=connector_id, method=normalized_method, path=path,
                payload=payload, query=query, approved=approved,
                approval_reference=approval_reference,
            )
        except Exception as exc:
            self.evidence_function_runtime.record_activity(
                self.integration_function_registry.parent["function_id"] + ".080",
                "external_connector.request", actor=safe_actor, outcome="failed",
                details={
                    "connector_id": str(connector_id)[:80],
                    "method": normalized_method[:10], "path": safe_path,
                    "error_type": type(exc).__name__,
                    "secret_values_exposed": False,
                },
            )
            self.kernel.record_event(
                "omega.integration.external_connector.failed",
                {
                    "connector_id": str(connector_id)[:80],
                    "method": normalized_method[:10], "path": safe_path,
                    "error_type": type(exc).__name__,
                    "sensitive_material_exposed": False,
                },
                actor_id=safe_actor,
            )
            raise
        self.evidence_function_runtime.record_activity(
            self.integration_function_registry.parent["function_id"] + ".080",
            "external_connector.request", actor=safe_actor, outcome="completed",
            details={
                "connector_id": connector_id, "method": normalized_method,
                "path": safe_path, "http_status": result["http_status"],
                "external_data_transmitted": result["external_data_transmitted"],
                "secret_values_exposed": False,
            },
        )
        self.kernel.record_event(
            "omega.integration.external_connector.called",
            {
                "connector_id": connector_id, "method": normalized_method,
                "path": safe_path, "http_status": result["http_status"],
                "external_data_transmitted": result["external_data_transmitted"],
                "approval_case_id": approval_case.get("case_id") if approval_case else None,
                "approver_id": approval_case.get("approver_id") if approval_case else None,
                "sensitive_material_exposed": False,
            },
            actor_id=safe_actor,
        )
        return result

    def execute_integration_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Validate one integration contract locally; never transmit external data."""
        self._require_authority()
        result = self.integration_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "integration_subfunction.request",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "failed")),
            details={
                "executed": result.get("executed", False),
                "connector_invoked": result.get("result", {}).get("connector_invoked", False),
                "external_data_transmitted": result.get("result", {}).get(
                    "external_data_transmitted", False
                ),
            },
        )
        return result

    def execute_resource_subfunction(
        self, function_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Inspect local infrastructure resources without changing system state."""
        self._require_authority()
        result = self.resource_function_runtime.execute(function_id, payload)
        self.evidence_function_runtime.record_activity(
            function_id, "resource_subfunction.request",
            actor=str((payload or {}).get("actor", "omega")),
            outcome=str(result.get("status", "failed")),
            details={"executed": result.get("executed", False),
                     "mutation_applied": result.get("mutation_applied", False)},
        )
        return result

    def status(self) -> dict[str, Any]:
        """Return operational state without implying deployment certification."""
        authority = self.kernel.registry.get(self.module_id)
        if authority is None or authority.state is not ModuleState.ENABLED:
            raise RuntimeError("OMEGA control authority is not enabled")

        # Status is an explicit full diagnostic request, so initialize all layers
        # before collecting service counts and component health.
        self._initialize_services()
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
            "context_intelligence": self.context.summary(),
            "function_catalog": self.main_function_registry.validate(),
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
            "agent_fleet": self.agent_fleet.status(),
            "agent_coordination": self.coordination.status(),
            "agent_count": len(self.agent_fleet.status()["agents"]),
            "external_components": list_pinned_components(),
            "external_connectors": self.external_connector_transport.list_connectors(),
            "external_component_count": len(list_pinned_components()),
            "service_count": len(services),
            "initialized_service_count": sum(
                1 for service in services.values() if service["initialized"]
            ),
        }

    def bind_service(self, name: str, service: object) -> None:
        """Bind one already-constructed host service without replacing other adapters."""
        self._require_authority()
        if not isinstance(name, str) or not name or not name.replace("_", "").isalnum():
            raise ValueError("service name must be a non-empty alphanumeric identifier")
        if service is None:
            raise ValueError("service must be initialized")
        self._services[name] = service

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
        self._services.update(normalized)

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
            previous_state = previous.state if previous is not None else None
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
                if previous_state is not None:
                    self.kernel.registry.restore(module_id, previous_state)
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
            previous_state = previous.state if previous is not None else None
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
                if previous_state is not None:
                    self.kernel.registry.restore(module_id, previous_state)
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
