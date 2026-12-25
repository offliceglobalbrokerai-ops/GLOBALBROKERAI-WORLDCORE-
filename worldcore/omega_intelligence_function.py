"""Operational, bounded runtime for OMEGA Intelligence & Evolution Center.

The 100 capabilities inspect local OMEGA state, organize verified context,
produce analysis and reviewable proposals. They never train external models,
perform internet research, change policies, deploy code, or execute plans.
"""
from __future__ import annotations

import re
from typing import Any

from worldcore.omega_intelligence_function_registry import OMEGA_INTELLIGENCE_CENTER_ID


class OmegaIntelligenceFunctionRuntime:
    """Execute the 100 registered intelligence capabilities through local adapters.

    Every sequence has a deterministic dispatch path. Outputs distinguish measured
    facts from proposals and explicitly mark actions that require human approval.
    """

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.intelligence_function_registry

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_INTELLIGENCE_CENTER_ID,
            "total": len(items),
            "implemented": len(items),
            "adapter_required": 0,
            "execution_mode": "local_analysis_and_reviewable_proposals",
            "production_mutations_enabled": False,
            "external_research_enabled": False,
            "model_training_enabled": False,
            "capabilities": [
                {**item, "execution_status": "native_local_handler"}
                for item in items
            ],
        }

    @staticmethod
    def _limit(payload: dict[str, Any], default: int = 100) -> int:
        value = payload.get("limit", default)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        return value

    @staticmethod
    def _text(payload: dict[str, Any], key: str, *, required: bool = False,
              maximum: int = 1000) -> str:
        value = payload.get(key, "")
        if not isinstance(value, str) or len(value) > maximum:
            raise ValueError(f"{key} must be text of at most {maximum} characters")
        value = value.strip()
        if required and not value:
            raise ValueError(f"{key} is required")
        return value

    def _system_snapshot(self) -> dict[str, Any]:
        modules = self.omega.kernel.list_modules()
        services = self.omega._services
        graph = self.omega.validate_all_function_links()
        health = self.omega.kernel.health.report()
        return {
            "health": health,
            "module_count": len(modules),
            "enabled_module_count": sum(m.state.value == "enabled" for m in modules),
            "modules": [
                {"module_id": m.module_id, "version": m.version,
                 "state": m.state.value, "dependencies": list(m.dependencies)}
                for m in modules
            ],
            "service_count": len(services),
            "initialized_services": sorted(
                name for name, service in services.items() if service is not None
            ),
            "function_graph": graph,
            "audit_integrity": self.omega.audit_integrity(),
        }

    def _knowledge(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        limit = self._limit(data)
        query = self._text(data, "query", maximum=500)
        decisions = self.omega.list_decisions(limit=limit)
        conflicts = self.omega.list_context_conflicts(limit=limit)
        relations = self.omega.list_module_relations(limit=limit)
        if sequence in {11, 12, 13, 14, 15, 19, 20}:
            matches = decisions
            if query:
                needle = query.casefold()
                matches = [row for row in decisions if needle in str(row).casefold()]
            return {
                "query": query, "knowledge_records": matches,
                "knowledge_count": len(matches), "module_relations": relations,
                "open_conflicts": [row for row in conflicts if row.get("status") == "open"],
                "source": "local_omega_context", "external_sources_checked": False,
            }
        if sequence in {16, 17, 18}:
            refs = data.get("evidence_refs", [])
            if not isinstance(refs, list) or len(refs) > 100 or any(
                not isinstance(ref, str) or not ref.strip() or len(ref) > 500 for ref in refs
            ):
                raise ValueError("evidence_refs must be a list of at most 100 non-empty strings")
            known = {
                ref for row in decisions for evidence in row.get("evidence", [])
                if isinstance(evidence, dict)
                for ref in evidence.get("evidence_refs", [])
            }
            return {
                "sources": [{"reference": ref, "known_in_omega_context": ref in known}
                            for ref in refs],
                "source_count": len(refs),
                "trust_score_generated": False,
                "human_source_verification_required": True,
            }
        return {
            "knowledge_count": len(decisions), "relation_count": len(relations),
            "conflict_count": len(conflicts),
            "duplicate_detection": "exact_record_identity_only",
            "automatic_merge_performed": False,
        }

    def _history(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        history = self.omega.audit_history(limit=self._limit(data))
        reviews = history.get("agent_reviews", [])
        accepted = [row for row in reviews if row.get("outcome") == "accepted"]
        rejected = [row for row in reviews if row.get("outcome") == "rejected"]
        decisions = history.get("decisions", [])
        events = history.get("events", [])
        if sequence in {21, 22, 23, 24, 25, 26, 27, 28, 29, 30}:
            return {
                "review_count": len(reviews), "accepted_review_count": len(accepted),
                "rejected_review_count": len(rejected),
                "decision_count": len(decisions), "event_count": len(events),
                "verified_learning_candidates": [
                    {"task_id": row.get("task_id"), "agent_id": row.get("agent_id"),
                     "findings": row.get("findings", ""), "reviewer": row.get("reviewer")}
                    for row in accepted
                ],
                "model_weights_changed": False,
                "training_executed": False,
                "human_review_required": True,
            }
        return {
            "history": history, "history_metrics": {
                "reviews": len(reviews), "accepted": len(accepted),
                "rejected": len(rejected), "decisions": len(decisions),
                "events": len(events),
            },
            "learning_update": "proposal_only",
            "model_weights_changed": False,
        }

    def _research(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        query = self._text(data, "query", maximum=1000)
        options = data.get("options", [])
        if not isinstance(options, list) or len(options) > 50:
            raise ValueError("options must be a list of at most 50 items")
        if sequence in {38, 39} and options:
            if any(not isinstance(item, dict) for item in options):
                raise ValueError("each option must be an object")
            comparison = self.omega.decision_engine.evaluate(
                query or "technology_option_comparison", options
            )
            return {
                "query": query, "comparison": comparison,
                "external_research_performed": False,
                "recommendation_is_advisory": True,
            }
        return {
            "research_question": query,
            "research_domain": data.get("domain", "unspecified"),
            "research_plan": [
                "define_scope_and_success_criteria",
                "collect_primary_sources",
                "verify_source_dates_and_provenance",
                "compare_alternatives_and_constraints",
                "record_findings_for_human_review",
            ],
            "candidate_options": options,
            "external_research_performed": False,
            "sources_verified": False,
            "result_status": "research_plan_created",
        }

    def _agents(self, sequence: int) -> dict[str, Any]:
        fleet = self.omega.agent_fleet.status()
        agents = fleet.get("agents", [])
        domains: dict[str, int] = {}
        for agent in agents:
            domain = str(agent.get("domain", "unspecified"))
            domains[domain] = domains.get(domain, 0) + 1
        return {
            "agent_fleet": fleet,
            "agent_count": len(agents),
            "domain_coverage": domains,
            "capability_review": "inventory_only",
            "new_agent_created": False,
            "agent_configuration_changed": False,
            "requested_analysis": self.registry.list_subfunctions()[sequence - 1]["name"],
        }

    def _diagnostics(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        snapshot = self._system_snapshot()
        conflicts = self.omega.list_context_conflicts(status="open", limit=self._limit(data))
        services = snapshot["initialized_services"]
        registered = snapshot["function_graph"]
        findings = []
        if not snapshot["audit_integrity"].get("valid", False):
            findings.append({"severity": "critical", "code": "audit_integrity_failed"})
        if conflicts:
            findings.append({"severity": "high", "code": "open_context_conflicts",
                             "count": len(conflicts)})
        if len(services) == 0:
            findings.append({"severity": "high", "code": "no_services_bound"})
        if not registered.get("valid", False):
            findings.append({"severity": "high", "code": "function_registry_invalid"})
        return {
            "system_snapshot": snapshot,
            "open_conflicts": conflicts,
            "findings": findings,
            "finding_count": len(findings),
            "root_cause_confirmed": False,
            "automatic_repair_performed": False,
            "sequence": sequence,
        }

    def _simulate(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        scenario = data.get("scenario", {})
        if not isinstance(scenario, dict) or len(scenario) > 64:
            raise ValueError("scenario must be an object with at most 64 fields")
        return {
            "scenario_id": self._text(data, "scenario_id", maximum=120) or None,
            "scenario": scenario,
            "simulation_type": self.registry.list_subfunctions()[sequence - 1]["name"],
            "input_validated": True,
            "simulation_engine": "bounded_input_review",
            "quantitative_prediction": None,
            "assumptions": data.get("assumptions", []),
            "environment_modified": False,
            "note": "No production workload or external system was simulated.",
        }

    def _optimize(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        snapshot = self._system_snapshot()
        metrics = data.get("metrics", {})
        if not isinstance(metrics, dict) or len(metrics) > 64:
            raise ValueError("metrics must be an object with at most 64 fields")
        recommendations = []
        if snapshot["module_count"] == 0:
            recommendations.append("Review module registration and dependency coverage.")
        if snapshot["service_count"] < 1:
            recommendations.append("Bind and verify required native services.")
        if not snapshot["audit_integrity"].get("valid", False):
            recommendations.append("Stop change proposals and investigate audit integrity.")
        if not recommendations:
            recommendations.append("Collect workload-specific baseline metrics before optimizing.")
        return {
            "optimization_target": self.registry.list_subfunctions()[sequence - 1]["name"],
            "observed_system_snapshot": snapshot,
            "operator_metrics": metrics,
            "recommendations": recommendations,
            "measured_performance_gain": None,
            "changes_applied": False,
            "approval_required_for_changes": True,
        }

    def _design(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        title = self._text(data, "title", maximum=200)
        objective = self._text(data, "objective", maximum=2000)
        proposed_id = self._text(data, "module_id", maximum=120)
        if proposed_id and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", proposed_id):
            raise ValueError("module_id contains unsupported characters")
        return {
            "design_type": self.registry.list_subfunctions()[sequence - 1]["name"],
            "title": title or "OMEGA proposed component",
            "objective": objective,
            "proposed_module_id": proposed_id or None,
            "proposal": {
                "scope": objective or "To be defined by the requester.",
                "interfaces": ["input_contract", "output_contract", "error_contract"],
                "required_controls": ["authorization", "audit", "tests", "rollback_plan"],
                "implementation_status": "proposal_only",
            },
            "files_created": False,
            "module_registered": False,
            "api_published": False,
            "approval_required": True,
        }

    def _evolution(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        graph = self.omega.validate_all_function_links()
        capabilities = self.list_capabilities()
        evidence = self.omega.evidence_function_runtime.list_evidence(
            parent_function_id=OMEGA_INTELLIGENCE_CENTER_ID, limit=100
        )
        activity = []
        for row in evidence:
            activity.extend(self.omega.evidence_function_runtime.list_activity(
                row["function_id"], limit=1
            ))
        return {
            "evolution_review": self.registry.list_subfunctions()[sequence - 1]["name"],
            "function_graph_valid": graph.get("valid", False),
            "registered_capabilities": capabilities["total"],
            "implemented_local_handlers": capabilities["implemented"],
            "evidence_records": len(evidence),
            "recent_activity_records": len(activity),
            "development_objective": self._text(data, "objective", maximum=1000),
            "recommended_next_step": "review_findings_and_submit_approved_change_request",
            "system_changed": False,
            "production_mutations_enabled": False,
        }

    def _dispatch(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        if sequence <= 10:
            snapshot = self._system_snapshot()
            if sequence == 1:
                return snapshot
            if sequence == 2:
                return {"modules": snapshot["modules"], "module_count": snapshot["module_count"]}
            if sequence == 3:
                return {"function_graph": snapshot["function_graph"]}
            if sequence == 4:
                return {"capabilities": self.list_capabilities()}
            if sequence == 5:
                return {"dependencies": [
                    {"module_id": row["module_id"], "dependencies": row["dependencies"]}
                    for row in snapshot["modules"]
                ]}
            if sequence == 6:
                return {"module_count": snapshot["module_count"],
                        "service_count": snapshot["service_count"],
                        "agent_fleet": self.omega.agent_fleet.status()}
            if sequence == 7:
                return {"health": snapshot["health"], "audit_integrity": snapshot["audit_integrity"]}
            if sequence == 8:
                return {"service_count": snapshot["service_count"],
                        "initialized_services": snapshot["initialized_services"]}
            if sequence == 9:
                return {"constraints": [
                    "local_state_only", "no_automatic_policy_changes",
                    "no_external_execution", "human_approval_for_mutations"
                ]}
            return {"system_overview": snapshot, "readiness": "development"}
        if sequence <= 20:
            return self._knowledge(sequence, data)
        if sequence <= 30:
            return self._history(sequence, data)
        if sequence <= 40:
            return self._research(sequence, data)
        if sequence <= 50:
            return self._agents(sequence)
        if sequence <= 60:
            return self._diagnostics(sequence, data)
        if sequence <= 70:
            return self._simulate(sequence, data)
        if sequence <= 80:
            return self._optimize(sequence, data)
        if sequence <= 90:
            return self._design(sequence, data)
        return self._evolution(sequence, data)

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Intelligence Center subfunction")
        sequence = item["sequence"]
        result = self._dispatch(sequence, data)
        self.omega.kernel.record_event(
            "omega.intelligence.subfunction.executed",
            {"function_id": function_id, "sequence": sequence,
             "result_type": type(result).__name__, "mutation_applied": False},
            actor_id=str(data.get("actor", "omega"))[:120],
        )
        return {
            "function_id": function_id,
            "parent_function_id": OMEGA_INTELLIGENCE_CENTER_ID,
            "name": item["name"],
            "status": "completed",
            "executed": True,
            "execution_authorized": False,
            "mutation_applied": False,
            "result": result,
        }
