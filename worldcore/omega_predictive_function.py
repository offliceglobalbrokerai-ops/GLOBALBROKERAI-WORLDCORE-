"""Native, read-only runtime for OMEGA 010 predictive coordination.

All 100 registered capabilities have explicit dispatch routes. The runtime
uses local kernel, OMEGA registry, health and audit data plus bounded
operator-supplied metrics. Predictions are heuristic indicators, not guarantees.
It never changes production state; change proposals require human approval.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean
from typing import Any

from worldcore.omega_predictive_function_registry import OMEGA_PREDICTIVE_CENTER_ID


class OmegaPredictiveFunctionRuntime:
    """Bounded local analysis, trend evaluation, simulation and advisory planning."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.predictive_function_registry
        self._handlers = {
            sequence: self._build_handler(sequence)
            for sequence in range(1, 101)
        }

    def _build_handler(self, sequence: int):
        def handler(payload: dict[str, Any]) -> dict[str, Any]:
            return self._run(sequence, payload)
        return handler

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_PREDICTIVE_CENTER_ID,
            "total": len(items),
            "implemented": len(self._handlers),
            "dispatch_ready": len(self._handlers),
            "execution_mode": "native_local_read_only_analysis_and_approval_gated_proposals",
            "production_mutations_enabled": False,
            "external_system_access_enabled": False,
            "human_approval_required_for_changes": True,
            "capabilities": [
                {**item, "execution_status": "native_handler"}
                for item in items
            ],
        }

    @staticmethod
    def _validate_payload(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict) or len(payload) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        return payload

    @staticmethod
    def _bounded_limit(payload: dict[str, Any]) -> int:
        value = payload.get("limit", 100)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        return value

    def _snapshot(self, limit: int) -> dict[str, Any]:
        modules = self.omega.kernel.list_modules()
        graph = self.omega.validate_all_function_links()
        health = self.omega.kernel.health.report()
        history = self.omega.audit_history(limit=limit)
        events = history.get("events", [])
        action_counts = Counter(str(row.get("name", row.get("action", "unknown"))) for row in events)
        states = Counter(module.state.value for module in modules)
        dependencies = [
            {"module_id": module.module_id, "dependency": dependency}
            for module in modules for dependency in module.dependencies
        ]
        return {
            "modules": [
                {"module_id": module.module_id, "version": module.version,
                 "state": module.state.value, "dependencies": list(module.dependencies)}
                for module in modules
            ],
            "module_count": len(modules),
            "module_state_counts": dict(states),
            "dependency_edges": dependencies,
            "dependency_edge_count": len(dependencies),
            "function_graph": graph,
            "health": health,
            "audit_integrity": self.omega.audit_integrity(),
            "event_count_in_window": len(events),
            "event_type_counts": dict(action_counts),
            "open_conflicts": self.omega.list_context_conflicts(status="open", limit=limit),
            "service_count": len(self.omega._services),
            "measurement_scope": "local_omega_kernel_and_audit",
        }

    @staticmethod
    def _metric_summary(metrics: Any) -> dict[str, Any]:
        if not isinstance(metrics, dict) or len(metrics) > 64:
            raise ValueError("metrics must be an object with at most 64 fields")
        summary = {}
        for name, values in metrics.items():
            if not isinstance(name, str) or not name or len(name) > 100:
                raise ValueError("metric names must be non-empty text of at most 100 characters")
            if not isinstance(values, list) or not 1 <= len(values) <= 500:
                raise ValueError(f"metric {name} must be a list containing 1..500 numbers")
            numbers = []
            for value in values:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"metric {name} contains a non-numeric value")
                number = float(value)
                if not (-1e12 < number < 1e12):
                    raise ValueError(f"metric {name} contains an out-of-range value")
                numbers.append(number)
            delta = numbers[-1] - numbers[0] if len(numbers) > 1 else 0.0
            summary[name] = {
                "sample_count": len(numbers), "latest": numbers[-1],
                "minimum": min(numbers), "maximum": max(numbers),
                "mean": mean(numbers), "delta": delta,
                "trend": "increasing" if delta > 0 else "decreasing" if delta < 0 else "stable",
                "linear_next_estimate": numbers[-1] + delta / (len(numbers) - 1) if len(numbers) > 1 else numbers[-1],
                "forecast_method": "simple_endpoint_slope",
            }
        return summary

    def _run(self, sequence: int, payload: dict[str, Any]) -> dict[str, Any]:
        limit = self._bounded_limit(payload)
        snapshot = self._snapshot(limit)
        metrics = self._metric_summary(payload.get("metrics", {}))
        modules = snapshot["modules"]
        edges = snapshot["dependency_edges"]
        findings: list[dict[str, Any]] = []
        recommendations: list[str] = []

        if sequence <= 10:
            if sequence == 1:
                result = {"capabilities": self.list_capabilities(), "system": snapshot}
            elif sequence in (2, 3):
                result = {"nodes": modules, "edges": edges, "edge_count": len(edges),
                          "scope": "kernel_declared_dependencies"}
            elif sequence == 4:
                indegree = Counter(edge["dependency"] for edge in edges)
                result = {"dependency_in_degree": dict(indegree),
                          "high_dependency_nodes": [key for key, count in indegree.items() if count > 3],
                          "critical_path_exact": False}
            elif sequence == 5:
                result = {"single_module_failure_scenarios": [
                    {"module_id": row["module_id"], "state": row["state"],
                     "direct_dependents": [edge["module_id"] for edge in edges if edge["dependency"] == row["module_id"]]}
                    for row in modules
                ], "failure_probability_calculated": False}
            elif sequence == 6:
                result = {"module_count": len(modules), "dependency_edge_count": len(edges),
                          "services_count": snapshot["service_count"],
                          "workload_bottlenecks_measured": False}
            elif sequence == 7:
                result = {"module_ownership_inventory": [
                    {"module_id": row["module_id"], "declared_dependency_count": len(row["dependencies"])}
                    for row in modules
                ], "semantic_duplicate_detection": False}
            elif sequence == 8:
                result = {"registered_main_functions": snapshot["function_graph"].get("main_function_count"),
                          "registered_subfunctions": snapshot["function_graph"].get("subfunction_count"),
                          "registry_valid": snapshot["function_graph"].get("valid", False)}
            elif sequence == 9:
                result = {"change": payload.get("change", {}),
                          "affected_modules": self._affected_modules(payload.get("change", {}), modules, edges),
                          "production_change_performed": False}
            else:
                result = {"system": snapshot, "metrics": metrics}
        elif sequence <= 20:
            result = {"system": snapshot, "metrics": metrics,
                      "trend_analysis": metrics,
                      "telemetry_source": "operator_supplied_metrics" if metrics else "not_supplied"}
            if sequence == 19:
                result["correlated_event_types"] = snapshot["event_type_counts"]
            if sequence == 20:
                result["time_series_storage"] = False
        elif sequence <= 30:
            result = {"system": snapshot, "metrics": metrics, "predictions": {
                name: {"next_estimate": item["linear_next_estimate"], "trend": item["trend"],
                       "confidence": "not_calibrated"}
                for name, item in metrics.items()
            }, "prediction_method": "bounded_linear_endpoint_slope",
                "prediction_guaranteed": False}
            if sequence == 30:
                result["accuracy_evaluation"] = "requires_actuals_by_metric"
                actuals = payload.get("actuals", {})
                if actuals and not isinstance(actuals, dict):
                    raise ValueError("actuals must be an object")
                result["actuals_comparison"] = {
                    name: {"predicted": metrics[name]["linear_next_estimate"], "actual": value,
                           "absolute_error": abs(metrics[name]["linear_next_estimate"] - float(value))}
                    for name, value in actuals.items()
                    if name in metrics and isinstance(value, (int, float)) and not isinstance(value, bool)
                }
        elif sequence <= 40:
            result = {"system": snapshot, "metrics": metrics, "findings": findings,
                      "diagnostic_scope": "local_registry_health_audit_and_supplied_metrics"}
            if not snapshot["audit_integrity"].get("ok", False):
                findings.append({"severity": "critical", "code": "audit_integrity_failed"})
            if not snapshot["function_graph"].get("valid", False):
                findings.append({"severity": "high", "code": "function_registry_invalid"})
            if snapshot["open_conflicts"]:
                findings.append({"severity": "medium", "code": "open_context_conflicts",
                                 "count": len(snapshot["open_conflicts"])})
            for name, metric in metrics.items():
                if metric["trend"] == "increasing" and metric["latest"] > metric["mean"]:
                    findings.append({"severity": "review", "code": "rising_metric", "metric": name})
            result["probable_root_cause"] = "not_confirmed"
            result["automatic_repair_performed"] = False
        elif sequence <= 50:
            scenario = payload.get("scenario", {})
            if not isinstance(scenario, dict) or len(scenario) > 64:
                raise ValueError("scenario must be an object with at most 64 fields")
            result = {
                "scenario": scenario,
                "simulation_type": self.registry.get_subfunction(
                    f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}")["name"],
                "simulation_engine": "deterministic_dependency_and_capacity_scenario",
                "affected_modules": self._affected_modules(scenario, modules, edges),
                "assumptions": payload.get("assumptions", []),
                "quantitative_prediction": None,
                "production_environment_modified": False,
                "simulation_is_full_fidelity": False,
            }
            if sequence == 48:
                result["comparison"] = {"scenario_count": len(payload.get("scenarios", [])),
                                        "ranking_available_when_numeric_metrics_supplied": True}
            if sequence == 50:
                result["evidence_persisted"] = False
        elif sequence <= 60:
            result = {"system": snapshot, "metrics": metrics, "recommendations": recommendations,
                      "optimization_target": self.registry.get_subfunction(
                          f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}")["name"],
                      "measured_gain": None, "changes_applied": False}
            if snapshot["service_count"] == 0:
                recommendations.append("Bind and verify required native services.")
            if not snapshot["function_graph"].get("valid", False):
                recommendations.append("Resolve function registry linkage before optimization.")
            for name, metric in metrics.items():
                if metric["trend"] == "increasing":
                    recommendations.append(f"Review rising metric '{name}' against an approved capacity threshold.")
            if not recommendations:
                recommendations.append("Collect a representative workload baseline before selecting an optimization.")
        elif sequence <= 70:
            change = payload.get("change", {})
            if not isinstance(change, dict) or len(change) > 64:
                raise ValueError("change must be an object")
            result = {
                "change_proposal": change,
                "affected_modules": self._affected_modules(change, modules, edges),
                "preconditions": ["valid_dependency_graph", "verified_backup", "approved_change_window",
                                  "tested_rollback", "human_approval"],
                "rollback_plan_required": True,
                "approval_recorded": False,
                "change_applied": False,
            }
        elif sequence <= 80:
            result = {"system": snapshot, "recommendations": recommendations,
                      "proposal_only": True, "changes_applied": False,
                      "review_inputs": {"metrics": metrics, "operator_context": payload.get("context", {})}}
            if not snapshot["audit_integrity"].get("ok", False):
                recommendations.append("Block optimization proposals until audit integrity is restored.")
            if snapshot["open_conflicts"]:
                recommendations.append("Resolve open OMEGA context conflicts before approving system changes.")
            if not recommendations:
                recommendations.append("No high-confidence change proposal can be derived from current local evidence.")
            result["evidence_refs"] = payload.get("evidence_refs", [])
        elif sequence <= 90:
            result = {
                "security_review": self.registry.get_subfunction(
                    f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}")["name"],
                "audit_integrity": snapshot["audit_integrity"],
                "function_graph_valid": snapshot["function_graph"].get("valid", False),
                "approval_required": True,
                "automatic_authority_granted": False,
                "scope_limit": payload.get("scope_limit", "recommendation_only"),
                "rollback_required": True,
                "production_mutation_performed": False,
            }
            if sequence == 89 and (not snapshot["audit_integrity"].get("ok", False)
                                   or not snapshot["function_graph"].get("valid", False)):
                result["optimization_status"] = "blocked"
                result["block_reasons"] = ["audit_integrity_or_registry_validation_failed"]
            if sequence == 90:
                result["decision_evidence"] = {"audit_integrity": snapshot["audit_integrity"],
                                               "findings": findings}
        else:
            result = {
                "system": snapshot, "metrics": metrics,
                "learning_source": "verified_local_audit_and_operator_actuals",
                "model_training_performed": False,
                "model_weights_changed": False,
                "model_version_changed": False,
                "recommendations": recommendations,
                "central_optimization_loop": {
                    "observe": True, "analyze": True, "predict": bool(metrics),
                    "simulate": bool(payload.get("scenario")),
                    "propose": True, "human_approval_required": True,
                    "execute_production_change": False,
                },
            }
            if sequence == 92:
                actuals = payload.get("actuals", {})
                result["prediction_vs_actual"] = {
                    name: {"predicted": item["linear_next_estimate"], "actual": actuals.get(name)}
                    for name, item in metrics.items()
                } if isinstance(actuals, dict) else {}
            if sequence == 97:
                result["metric_quality"] = {
                    name: {"sample_count": item["sample_count"], "finite_values": True}
                    for name, item in metrics.items()
                }
            if sequence == 98:
                result["signal_validation"] = "numeric_type_range_and_sample_count_checked"
            if sequence == 99:
                result["recommendation_audit"] = {"recommendation_count": len(recommendations),
                                                   "evidence_available": bool(payload.get("evidence_refs"))}
        return {
            "sequence": sequence,
            "capability": self.registry.get_subfunction(
                f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}")["name"],
            "result": result,
            "execution_mode": "native_local_read_only",
            "execution_authorized": False,
            "mutation_applied": False,
            "human_approval_required": True,
        }

    @staticmethod
    def _affected_modules(change: Any, modules: list[dict[str, Any]],
                          edges: list[dict[str, Any]]) -> list[str]:
        if not isinstance(change, dict):
            return []
        target = change.get("module_id", change.get("target_module"))
        if not isinstance(target, str) or not target:
            return []
        affected = {target}
        changed = True
        while changed:
            changed = False
            for edge in edges:
                if edge["dependency"] in affected and edge["module_id"] not in affected:
                    affected.add(edge["module_id"])
                    changed = True
        known = {row["module_id"] for row in modules}
        return sorted(affected & known)

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = self._validate_payload({} if payload is None else payload)
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Predictive Center subfunction")
        result = self._handlers[item["sequence"]](data)
        return {
            "function_id": function_id,
            "parent_function_id": OMEGA_PREDICTIVE_CENTER_ID,
            "name": item["name"],
            "status": "completed",
            "executed": True,
            **result,
        }

    def execute_chain(self, payloads: dict[int | str, dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(payloads, dict) or len(payloads) > 100:
            raise ValueError("payloads must be an object with at most 100 entries")
        results = []
        for key in sorted(payloads, key=lambda value: int(value)):
            sequence = int(key)
            if not 1 <= sequence <= 100 or not isinstance(payloads[key], dict):
                raise ValueError("each chain item needs a sequence in 1..100 and an object payload")
            results.append(self.execute(f"{OMEGA_PREDICTIVE_CENTER_ID}.{sequence:03d}", payloads[key]))
        return {"status": "completed", "requested_count": len(results),
                "completed_count": len(results), "results": results,
                "production_mutations_enabled": False}
