"""Bounded read-only runtime for OMEGA agent workforce management."""
from __future__ import annotations

from typing import Any

from worldcore.omega_workforce_function_registry import OMEGA_WORKFORCE_CENTER_ID


class OmegaWorkforceFunctionRuntime:
    """Expose operational inventory and diagnostics without dispatching agent work."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.workforce_function_registry

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_WORKFORCE_CENTER_ID,
            "total": len(items),
            "implemented": len(items),
            "execution_mode": "native_read_only_workforce_inventory",
            "agent_task_dispatch_enabled": False,
            "agent_creation_enabled": False,
            "configuration_mutations_enabled": False,
            "human_approval_required_for_operations": True,
            "capabilities": items,
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 32:
            raise ValueError("payload must be an object with at most 32 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Workforce Center subfunction")
        limit = data.get("limit", 100)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        fleet = self.omega.agent_fleet.status()
        agents = fleet.get("agents", [])
        tasks = fleet.get("tasks", [])
        sequence = item["sequence"]
        result = {
            "requested_capability": item["name"],
            "agent_fleet": fleet,
            "agent_count": len(agents),
            "task_count": len(tasks),
            "active_task_count": sum(
                1 for task in tasks
                if str(task.get("state", "")).casefold() in {"queued", "running", "in_progress"}
            ),
            "failed_task_count": sum(
                1 for task in tasks if str(task.get("state", "")).casefold() == "failed"
            ),
            "execution_scope": "read_only_inventory_and_diagnostics",
            "agent_task_dispatched": False,
            "agent_created": False,
            "configuration_changed": False,
            "human_approval_required": True,
        }
        if sequence in {1, 10, 31, 32, 33, 40, 100}:
            result["capability_catalog"] = self.list_capabilities()
        if sequence in {21, 22, 23, 24, 25, 26, 27, 28, 29, 30}:
            result["task_inventory"] = tasks[:limit]
        if sequence in {41, 42, 43, 44, 45, 46, 47, 48, 49, 50}:
            result["team_management"] = {
                "team_creation_performed": False,
                "team_membership_changed": False,
                "available_agent_inventory": agents[:limit],
            }
        if sequence >= 61 and sequence <= 70:
            result["authorization_review"] = {
                "authorization_granted": False,
                "policy_changed": False,
                "execution_requested": False,
            }
        return {
            "function_id": function_id,
            "parent_function_id": OMEGA_WORKFORCE_CENTER_ID,
            "name": item["name"],
            "status": "completed",
            "executed": True,
            "execution_authorized": False,
            "mutation_applied": False,
            "result": result,
        }
