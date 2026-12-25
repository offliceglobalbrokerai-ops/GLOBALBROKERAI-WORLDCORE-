"""Safe adapter-gated runtime for OMEGA Intelligence & Evolution Center."""
from __future__ import annotations

from typing import Any

from worldcore.omega_intelligence_function_registry import OMEGA_INTELLIGENCE_CENTER_ID


class OmegaIntelligenceFunctionRuntime:
    """Expose the 100 registered capabilities without pretending they are implemented.

    Each operation remains adapter-gated until a bounded, reviewed service handler
    is explicitly connected. This center can recommend changes but cannot apply
    production, security, permission, or execution mutations.
    """

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.intelligence_function_registry

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_INTELLIGENCE_CENTER_ID,
            "total": len(items),
            "implemented": 0,
            "adapter_required": len(items),
            "production_mutations_enabled": False,
            "capabilities": items,
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(payload, (dict, type(None))):
            raise TypeError("payload must be an object")
        if payload is not None and len(payload) > 64:
            raise ValueError("payload may contain at most 64 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Intelligence Center subfunction")
        result = {
            "function_id": function_id,
            "parent_function_id": OMEGA_INTELLIGENCE_CENTER_ID,
            "name": item["name"],
            "status": "adapter_required",
            "executed": False,
            "execution_authorized": False,
            "mutation_applied": False,
            "required_adapter": "reviewed_intelligence_service_handler",
        }
        self.omega.kernel.record_event(
            "omega.intelligence.subfunction.requested",
            {"function_id": function_id, "status": "adapter_required"},
            actor_id="omega",
        )
        return result
