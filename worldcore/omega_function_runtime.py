"""Safe execution layer for PICO–OMEGA Central Brain subfunctions.

Built-in handlers perform bounded, local operations through existing OMEGA APIs.
Capabilities requiring an external subsystem remain explicitly adapter-gated.
No arbitrary code execution or implicit external side effects are supported.
"""
from __future__ import annotations

from typing import Any, Callable

from worldcore.omega_function_registry import (
    PICO_OMEGA_CENTRAL_BRAIN_ID,
)
from worldcore.omega_adapters import OmegaAdapterRegistry


class OmegaSubfunctionRuntime:
    """Dispatch registered subfunctions to explicit, bounded implementations."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.function_registry
        self.adapters = OmegaAdapterRegistry(omega)
        self.adapters = OmegaAdapterRegistry(omega)
        self._handlers: dict[int, Callable[[dict[str, Any]], Any]] = {
            1: self._receive_command,
            2: self._normalize_request,
            3: self._analyze_request,
            4: self._classify_request,
            5: self._resolve_target,
            6: self._validate_request,
            7: self._prioritize,
            8: self._split_tasks,
            9: self._plan,
            10: self._plan,
            11: self._list_modules,
            12: self._list_modules,
            13: self._list_functions,
            14: self._list_subfunctions,
            17: self._validate_links,
            18: self._validate_links,
            19: self._dependency_graph,
            21: self._agent_status,
            23: self._select_agent,
            24: self._list_workflows,
            26: self._list_reviews,
            31: self._evaluate_decision,
            37: self._list_decisions,
            41: self._context_summary,
            43: self._audit_history,
            51: self._security_posture,
            52: self._check_capability,
            61: self._system_status,
            62: self._list_modules,
            63: self._service_status,
            66: self._audit_integrity,
            71: self._workflow_status,
            80: self._audit_history,
            91: self._system_status,
            93: self._audit_integrity,
            95: self._audit_history,
            96: self._validate_links,
            97: self._version_info,
            100: self._self_check,
        }

    def list_capabilities(self) -> dict[str, Any]:
        entries = self.registry.list_subfunctions()
        implemented = sum(item["sequence"] in self._handlers for item in entries)
        adapters = self.adapters.describe()
        return {
            "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
            "total": len(entries),
            "implemented": implemented,
            "adapter_attached": adapters["total"],
            "adapter_connected": adapters["connected"],
            "adapter_binding_pending": adapters["awaiting_service_binding"],
            "adapter_required": adapters["awaiting_service_binding"],
            "adapters": adapters,
            "capabilities": [
                {
                    **item,
                    "execution_status": (
                        "implemented" if item["sequence"] in self._handlers
                        else (
                            "adapter_connected"
                            if next((a["status"] for a in adapters["adapters"]
                                     if a["sequence"] == item["sequence"]), None) == "connected"
                            else "adapter_binding_pending"
                        )
                    ),
                }
                for item in entries
            ],
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict):
            raise TypeError("payload must be an object")
        if len(data) > 64:
            raise ValueError("payload may contain at most 64 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA subfunction")
        handler = self._handlers.get(item["sequence"])
        if handler is None:
            adapter_result = self.adapters.execute(item["sequence"], data)
            return {
                "function_id": function_id,
                "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
                "name": item["name"],
                **adapter_result,
                "required_adapter": self._required_adapter(item["sequence"]),
            }
        result = handler(data)
        return {
            "function_id": function_id,
            "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
            "name": item["name"],
            "status": "completed",
            "executed": True,
            "result": result,
        }

    @staticmethod
    def _required_adapter(sequence: int) -> str:
        if sequence in range(15, 21):
            return "function_registry_write_adapter"
        if sequence in range(21, 31):
            return "agent_fleet_adapter"
        if sequence in range(31, 41):
            return "decision_and_approval_adapter"
        if sequence in range(41, 51):
            return "knowledge_and_memory_adapter"
        if sequence in range(51, 61):
            return "security_policy_adapter"
        if sequence in range(61, 71):
            return "monitoring_and_recovery_adapter"
        if sequence in range(71, 81):
            return "workflow_scheduler_adapter"
        if sequence in range(81, 91):
            return "integration_gateway_adapter"
        return "quality_and_release_adapter"

    def _receive_command(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._normalize_request(data)

    def _normalize_request(self, data: dict[str, Any]) -> dict[str, Any]:
        command = data.get("command", data.get("text", ""))
        if not isinstance(command, str) or not command.strip():
            raise ValueError("payload.command must be non-empty text")
        if len(command) > 4000:
            raise ValueError("command must be at most 4000 characters")
        return {"command": " ".join(command.split()), "length": len(command.strip())}

    def _analyze_request(self, data: dict[str, Any]) -> dict[str, Any]:
        request = self._normalize_request(data)["command"]
        plan = self.omega.brain.plan(request).to_dict()
        return {
            "domain": plan["domain"],
            "risk_level": plan["risk_level"],
            "decision": plan["decision"],
            "approval_required": plan["approval_required"],
            "step_count": len(plan["steps"]),
            "plan": plan,
        }

    def _classify_request(self, data: dict[str, Any]) -> dict[str, Any]:
        return self._analyze_request(data)

    def _resolve_target(self, data: dict[str, Any]) -> dict[str, Any]:
        analysis = self._analyze_request(data)
        return {"domain": analysis["domain"], "recommended_agent": self.omega.brain._route(
            self._normalize_request(data)["command"].casefold()
        )[1]}

    def _validate_request(self, data: dict[str, Any]) -> dict[str, Any]:
        command = self._normalize_request(data)["command"]
        plan = self.omega.brain.plan(command).to_dict()
        return {
            "valid": True,
            "risk_level": plan["risk_level"],
            "approval_required": plan["approval_required"],
            "execution_authorized": False,
        }

    def _prioritize(self, data: dict[str, Any]) -> dict[str, Any]:
        tasks = data.get("tasks")
        if not isinstance(tasks, list):
            raise ValueError("payload.tasks must be a list")
        return self.omega.prioritize_tasks(tasks)

    def _split_tasks(self, data: dict[str, Any]) -> dict[str, Any]:
        objective = self._normalize_request(data)["command"]
        plan = self.omega.brain.plan(objective).to_dict()
        return {"objective": objective, "tasks": plan["steps"], "execution_authorized": False}

    def _plan(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.plan_objective(self._normalize_request(data)["command"])

    def _list_modules(self, data: dict[str, Any]) -> dict[str, Any]:
        modules = self.omega.kernel.list_modules()
        return {"modules": [
            {"module_id": m.module_id, "version": m.version, "state": m.state.value,
             "dependencies": list(m.dependencies)}
            for m in modules
        ], "count": len(modules)}

    def _list_functions(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.list_functions()

    def _list_subfunctions(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"subfunctions": self.registry.list_subfunctions(), "count": 100}

    def _validate_links(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.validate_function_links()

    def _dependency_graph(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.module_dependency_graph()

    def _agent_status(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.agent_fleet.status()

    def _select_agent(self, data: dict[str, Any]) -> dict[str, Any]:
        command = self._normalize_request(data)["command"]
        domain, agent_id = self.omega.brain._route(command.casefold())
        return {"domain": domain, "agent_id": agent_id, "selection_basis": "deterministic_domain_route"}

    def _list_workflows(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"workflows": self.omega.list_agent_workflows(data.get("limit", 100))}

    def _list_reviews(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"reviews": self.omega.list_agent_reviews(data.get("task_id"), data.get("limit", 100))}

    def _evaluate_decision(self, data: dict[str, Any]) -> dict[str, Any]:
        subject, options = data.get("subject"), data.get("options")
        if not isinstance(subject, str) or not isinstance(options, list):
            raise ValueError("payload.subject and payload.options are required")
        return self.omega.evaluate_decision(subject, options, budget=data.get("budget"))

    def _list_decisions(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"decisions": self.omega.list_decisions(data.get("subject"), data.get("limit", 100))}

    def _context_summary(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.context.summary()

    def _audit_history(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.audit_history(
            limit=data.get("limit", 100), action=data.get("action"),
            actor=data.get("actor"), search=data.get("search")
        )

    def _security_posture(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"kernel_health": self.omega.kernel.health.report(),
                "audit_integrity": self.omega.kernel.audit_integrity(),
                "execution_authorized": False}

    def _check_capability(self, data: dict[str, Any]) -> dict[str, Any]:
        module_id, capability = data.get("module_id"), data.get("capability")
        if not isinstance(module_id, str) or not isinstance(capability, str):
            raise ValueError("payload.module_id and payload.capability are required")
        return {"module_id": module_id, "capability": capability,
                "allowed": self.omega.kernel.policy.is_allowed(module_id, capability)}

    def _system_status(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.status()

    def _service_status(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"services": self.omega.status()["services"]}

    def _audit_integrity(self, data: dict[str, Any]) -> dict[str, Any]:
        return self.omega.audit_integrity()

    def _workflow_status(self, data: dict[str, Any]) -> dict[str, Any]:
        workflow_id = data.get("workflow_id")
        if not isinstance(workflow_id, str) or not workflow_id:
            raise ValueError("payload.workflow_id is required")
        return self.omega.get_agent_workflow(workflow_id)

    def _version_info(self, data: dict[str, Any]) -> dict[str, Any]:
        return {"omega_version": self.omega.version, "brain_version": self.omega.brain.version}

    def _self_check(self, data: dict[str, Any]) -> dict[str, Any]:
        links = self.omega.validate_function_links()
        capabilities = self.list_capabilities()
        return {"links": links, "capabilities": {
            "total": capabilities["total"],
            "implemented": capabilities["implemented"],
            "adapter_required": capabilities["adapter_required"],
        }, "valid": links["valid"] and capabilities["total"] == 100}
