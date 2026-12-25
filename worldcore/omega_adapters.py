"""Explicit adapter contracts for the 61 non-native PICO–OMEGA subfunctions.

Each catalog entry receives a stable adapter binding. Adapters resolve only
allowlisted methods on services explicitly bound by the host application.
Missing services/methods fail closed; no dynamic imports or arbitrary execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AdapterSpec:
    sequence: int
    adapter_id: str
    service_key: str
    method_name: str


# Every sequence not handled natively by OmegaSubfunctionRuntime is declared
# here exactly once. Method names are allowlisted adapter contracts.
_ADAPTER_ROWS = (
    (15, "function_registry_write_adapter", "function_registry", "register_function"),
    (16, "function_registry_write_adapter", "function_registry", "register_subfunction"),
    (20, "function_registry_write_adapter", "function_registry", "check_compatibility"),
    (22, "agent_fleet_adapter", "agent_fleet", "assign_agent"),
    (25, "agent_fleet_adapter", "agent_fleet", "dispatch_work"),
    (27, "agent_fleet_adapter", "agent_fleet", "evaluate_result"),
    (28, "agent_fleet_adapter", "agent_fleet", "approve_result"),
    (29, "agent_fleet_adapter", "agent_fleet", "list_work"),
    (30, "agent_fleet_adapter", "agent_fleet", "manage_teams"),
    (32, "decision_and_approval_adapter", "decision_engine", "evaluate"),
    (33, "decision_and_approval_adapter", "decision_engine", "compare_options"),
    (34, "decision_and_approval_adapter", "decision_engine", "assess_risk"),
    (35, "decision_and_approval_adapter", "decision_engine", "evaluate_evidence"),
    (36, "decision_and_approval_adapter", "decision_engine", "explain_decision"),
    (38, "decision_and_approval_adapter", "decision_engine", "review_decision"),
    (39, "decision_and_approval_adapter", "decision_engine", "forward_decision"),
    (40, "decision_and_approval_adapter", "approval_service", "process_approval"),
    (42, "knowledge_and_memory_adapter", "knowledge_store", "write_memory"),
    (44, "knowledge_and_memory_adapter", "knowledge_store", "search"),
    (45, "knowledge_and_memory_adapter", "knowledge_store", "link_knowledge"),
    (46, "knowledge_and_memory_adapter", "knowledge_store", "verify_sources"),
    (47, "knowledge_and_memory_adapter", "knowledge_store", "update_context"),
    (48, "knowledge_and_memory_adapter", "knowledge_store", "detect_conflicts"),
    (49, "knowledge_and_memory_adapter", "knowledge_store", "resolve_conflicts"),
    (50, "knowledge_and_memory_adapter", "knowledge_store", "verify_information"),
    (53, "security_policy_adapter", "security_service", "check_access"),
    (54, "security_policy_adapter", "identity_service", "verify_identity"),
    (55, "security_policy_adapter", "security_service", "update_policy"),
    (56, "security_policy_adapter", "security_service", "assess_threat"),
    (57, "security_policy_adapter", "security_service", "detect_anomaly"),
    (58, "security_policy_adapter", "security_service", "record_security_event"),
    (59, "security_policy_adapter", "incident_service", "coordinate_incident"),
    (60, "security_policy_adapter", "security_service", "run_security_audit"),
    (64, "monitoring_and_recovery_adapter", "monitoring_service", "measure_performance"),
    (65, "monitoring_and_recovery_adapter", "monitoring_service", "measure_resources"),
    (67, "monitoring_and_recovery_adapter", "diagnostics_service", "classify_error"),
    (68, "monitoring_and_recovery_adapter", "recovery_service", "coordinate_repair"),
    (69, "monitoring_and_recovery_adapter", "recovery_service", "recover"),
    (70, "monitoring_and_recovery_adapter", "backup_service", "verify_backup"),
    (72, "workflow_scheduler_adapter", "workflow_service", "manage_workflow"),
    (73, "workflow_scheduler_adapter", "workflow_service", "dispatch_approved"),
    (74, "workflow_scheduler_adapter", "workflow_service", "get_task_progress"),
    (75, "workflow_scheduler_adapter", "workflow_service", "handoff_task"),
    (76, "workflow_scheduler_adapter", "workflow_service", "manage_queue"),
    (77, "workflow_scheduler_adapter", "scheduler", "manage_deadlines"),
    (78, "workflow_scheduler_adapter", "scheduler", "allocate_resources"),
    (79, "workflow_scheduler_adapter", "workflow_service", "verify_completion"),
    (81, "integration_gateway_adapter", "message_bus", "publish_module_message"),
    (82, "integration_gateway_adapter", "service_gateway", "call_service"),
    (83, "integration_gateway_adapter", "api_gateway", "handle_request"),
    (84, "integration_gateway_adapter", "plugin_engine", "manage_plugin"),
    (85, "integration_gateway_adapter", "integration_gateway", "connect_service"),
    (86, "integration_gateway_adapter", "integration_gateway", "inspect_connector"),
    (87, "integration_gateway_adapter", "integration_gateway", "manage_interface"),
    (88, "integration_gateway_adapter", "integration_gateway", "inspect_data_flow"),
    (89, "integration_gateway_adapter", "integration_gateway", "synchronize"),
    (90, "integration_gateway_adapter", "event_bus", "process_event"),
    (92, "quality_and_release_adapter", "quality_service", "run_quality_check"),
    (94, "quality_and_release_adapter", "test_service", "inspect_test_results"),
    (98, "quality_and_release_adapter", "release_service", "plan_roadmap"),
    (99, "quality_and_release_adapter", "release_service", "coordinate_updates"),
)

ADAPTER_SPECS = tuple(AdapterSpec(*row) for row in _ADAPTER_ROWS)


class OmegaAdapterRegistry:
    """Routes a subfunction to its explicitly bound, allowlisted service method."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self._specs = {item.sequence: item for item in ADAPTER_SPECS}
        if len(self._specs) != 61:
            raise RuntimeError("OMEGA must declare exactly 61 external adapters")

    def describe(self) -> dict[str, Any]:
        bound = self.omega._services
        items = []
        for spec in ADAPTER_SPECS:
            service = bound.get(spec.service_key)
            method = getattr(service, spec.method_name, None) if service is not None else None
            items.append({
                "sequence": spec.sequence,
                "adapter_id": spec.adapter_id,
                "service_key": spec.service_key,
                "method": spec.method_name,
                "status": "connected" if callable(method) else "awaiting_service_binding",
            })
        return {
            "total": len(items),
            "connected": sum(item["status"] == "connected" for item in items),
            "awaiting_service_binding": sum(item["status"] != "connected" for item in items),
            "adapters": items,
        }

    def execute(self, sequence: int, payload: dict[str, Any]) -> dict[str, Any]:
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            raise TypeError("sequence must be an integer")
        spec = self._specs.get(sequence)
        if spec is None:
            raise KeyError("No external adapter is declared for this subfunction")
        if not isinstance(payload, dict):
            raise TypeError("adapter payload must be an object")
        if len(payload) > 64:
            raise ValueError("adapter payload may contain at most 64 fields")
        if any(
            not isinstance(key, str) or not key or len(key) > 128
            for key in payload
        ):
            raise ValueError("adapter payload keys must be non-empty text of at most 128 characters")
        service = self.omega._services.get(spec.service_key)
        method = getattr(service, spec.method_name, None) if service is not None else None
        if not callable(method):
            return {
                "status": "adapter_unavailable",
                "executed": False,
                "adapter_id": spec.adapter_id,
                "service_key": spec.service_key,
                "required_method": spec.method_name,
            }
        result = method(**payload)
        return {
            "status": "completed",
            "executed": True,
            "adapter_id": spec.adapter_id,
            "service_key": spec.service_key,
            "result": result,
        }
