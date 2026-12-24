"""OMEGA local control plane for the AI task workforce.

OMEGA is the explicit lifecycle authority for the local worker fleet. It does
not choose providers, execute arbitrary tools, or start background work during
application construction.
"""
from __future__ import annotations

from threading import RLock
from typing import Any
import json
import re
import sqlite3
from pathlib import Path

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.supervisor import TaskWorkerSupervisor
from worldcore.ai.worker import TaskWorker
from worldcore.ai.workforce import WORKERS


class OMEGAControlPlane:
    """Coordinate worker lifecycle and expose a privacy-safe operational view."""

    def __init__(
        self,
        worker: TaskWorker,
        orchestrator: AIOrchestrator,
        *,
        workers: int = 1,
        poll_interval: float = 2.0,
        agent_registry_path: str | Path = ":memory:",
    ) -> None:
        self._orchestrator = orchestrator
        self._supervisor = TaskWorkerSupervisor(
            worker, workers=workers, poll_interval=poll_interval
        )
        self._lock = RLock()
        self._kernel: Any | None = None
        self._decision_service: Any | None = None
        self._agent_registry_path = str(agent_registry_path)
        self._initialize_agent_registry()

    def _initialize_agent_registry(self) -> None:
        """Create a durable, declarative agent registry and seed known workforce profiles."""
        if self._agent_registry_path != ":memory:":
            Path(self._agent_registry_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS omega_agents (
                    agent_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    supported_tasks_json TEXT NOT NULL,
                    autonomy_level TEXT NOT NULL,
                    version TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL DEFAULT 'operator',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            for profile in WORKERS:
                connection.execute(
                    """INSERT OR IGNORE INTO omega_agents
                    (agent_id,name,description,capabilities_json,supported_tasks_json,
                     autonomy_level,version,enabled,source)
                    VALUES(?,?,?,?,?,?,?,1,'builtin')""",
                    (profile.worker_id, profile.name, profile.description,
                     json.dumps(list(profile.capabilities)),
                     json.dumps(list(profile.supported_tasks)),
                     profile.autonomy_level, profile.version),
                )

    def agent_inventory(self) -> dict[str, Any]:
        """Return persisted agent identities and declared capabilities, never execute them."""
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM omega_agents ORDER BY agent_id"
            ).fetchall()
        agents = [{
            "agent_id": row["agent_id"], "name": row["name"],
            "description": row["description"],
            "capabilities": json.loads(row["capabilities_json"]),
            "supported_tasks": json.loads(row["supported_tasks_json"]),
            "autonomy_level": row["autonomy_level"], "version": row["version"],
            "state": "enabled" if row["enabled"] else "disabled",
            "source": row["source"],
        } for row in rows]
        return {
            "authority": "OMEGA", "status": "available",
            "count": len(agents),
            "state_counts": {
                "enabled": sum(a["state"] == "enabled" for a in agents),
                "disabled": sum(a["state"] == "disabled" for a in agents),
            },
            "agents": agents,
        }

    def register_agent(
        self, agent_id: str, name: str, description: str,
        capabilities: list[str], supported_tasks: list[str],
        autonomy_level: str = "L0", version: str = "1.0.0",
    ) -> dict[str, Any]:
        """Persist a declarative agent profile; registration grants no execution rights."""
        token = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
        if not isinstance(agent_id, str) or not token.fullmatch(agent_id):
            raise ValueError("agent_id must be a lowercase canonical identifier")
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise ValueError("agent name is required and limited to 120 characters")
        if not isinstance(description, str) or len(description) > 1000:
            raise ValueError("agent description exceeds 1000 characters")
        if autonomy_level not in {"L0", "L1", "L2"}:
            raise ValueError("autonomy_level must be L0, L1 or L2")
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("version must use semantic major.minor.patch form")
        for field_name, values in (("capabilities", capabilities), ("supported_tasks", supported_tasks)):
            if not isinstance(values, list) or not 1 <= len(values) <= 32:
                raise ValueError(f"{field_name} must contain 1-32 entries")
            if any(not isinstance(v, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", v) for v in values):
                raise ValueError(f"{field_name} contains an invalid identifier")
            if len(set(values)) != len(values):
                raise ValueError(f"{field_name} entries must be unique")
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.execute(
                """INSERT INTO omega_agents
                (agent_id,name,description,capabilities_json,supported_tasks_json,
                 autonomy_level,version,enabled,source)
                VALUES(?,?,?,?,?,?,?,1,'operator')""",
                (agent_id, name.strip(), description, json.dumps(capabilities),
                 json.dumps(supported_tasks), autonomy_level, version),
            )
        return next(a for a in self.agent_inventory()["agents"] if a["agent_id"] == agent_id)

    def set_agent_enabled(self, agent_id: str, enabled: bool) -> dict[str, Any]:
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be boolean")
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            cursor = connection.execute(
                "UPDATE omega_agents SET enabled=? WHERE agent_id=?",
                (int(enabled), agent_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(agent_id)
        return next(a for a in self.agent_inventory()["agents"] if a["agent_id"] == agent_id)

    def bind_kernel(self, kernel: Any) -> None:
        """Attach the local kernel as OMEGA's authoritative module/policy/event plane.

        Binding is explicit and does not start modules or execute their code.
        """
        required = ("registry", "events", "health", "policy")
        if any(not hasattr(kernel, name) for name in required):
            raise TypeError("kernel does not expose the required control-plane interfaces")
        with self._lock:
            if self._kernel is not None and self._kernel is not kernel:
                raise RuntimeError("OMEGA is already bound to another kernel instance")
            self._kernel = kernel

    def bind_decision_service(self, decision_service: Any) -> None:
        """Attach the durable central policy decision point; binding is inert."""
        if not callable(getattr(decision_service, "evaluate", None)):
            raise TypeError("decision service must expose evaluate(request)")
        with self._lock:
            if self._decision_service is not None and self._decision_service is not decision_service:
                raise RuntimeError("OMEGA is already bound to another decision service")
            self._decision_service = decision_service

    def evaluate_policy(self, policy_request: Any) -> dict[str, Any]:
        """Evaluate one policy request through the central fail-closed decision point."""
        with self._lock:
            service = self._decision_service
        if service is None:
            raise RuntimeError("OMEGA central decision service is not bound")
        decision = service.evaluate(policy_request, record=True)
        return {
            "authority": "OMEGA",
            "allowed": bool(decision.allowed),
            "effect": decision.effect,
            "reason": decision.reason,
            "obligations": list(decision.obligations),
            "decision_id": decision.decision_id,
        }

    def module_inventory(self) -> dict[str, Any]:
        """Return metadata-only module inventory; never imports or executes modules."""
        with self._lock:
            kernel = self._kernel
        if kernel is None:
            return {
                "authority": "OMEGA",
                "status": "unbound",
                "modules": [],
                "count": 0,
            }
        modules = kernel.registry.list_modules()
        return {
            "authority": "OMEGA",
            "status": "bound",
            "count": len(modules),
            "state_counts": {
                state: sum(item.state.value == state for item in modules)
                for state in ("registered", "enabled", "disabled")
            },
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                    "dependency_constraints": dict(item.dependency_constraints),
                }
                for item in modules
            ],
            "event_subscribers": kernel.events.subscriber_count(),
        }

    def register_module(
        self,
        module_id: str,
        version: str,
        dependencies: tuple[str, ...] = (),
        dependency_constraints: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Register declarative module metadata through the single Kernel authority."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.register_module(
                module_id, version, dependencies, dependency_constraints
            )
            return self._module_record(entry)

    def unregister_module(self, module_id: str) -> dict[str, Any]:
        """Remove a disabled module only when Kernel confirms it has no dependents."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.unregister_module(module_id)
            return {
                "authority": "OMEGA",
                "module_id": entry.module_id,
                "version": entry.version,
                "state": "unregistered",
            }

    @staticmethod
    def _module_record(entry: Any) -> dict[str, Any]:
        return {
            "authority": "OMEGA",
            "module_id": entry.module_id,
            "version": entry.version,
            "state": entry.state.value,
            "dependencies": list(entry.dependencies),
            "dependency_constraints": dict(entry.dependency_constraints),
        }

    def enable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate an authorized-by-caller lifecycle transition through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.enable_module(module_id)
            return self._module_record(entry)

    def disable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate a dependency-safe module disable through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.disable_module(module_id)
            return self._module_record(entry)

    def start(self) -> dict[str, Any]:
        """Explicitly start the worker fleet; repeated starts are rejected."""
        with self._lock:
            self._supervisor.start()
            return self.snapshot()

    def stop(self, *, timeout: float = 5.0) -> dict[str, Any]:
        """Request graceful shutdown and report whether every worker exited."""
        stopped = self._supervisor.stop(timeout=timeout)
        state = self.snapshot()
        state["shutdown_complete"] = stopped
        return state

    def snapshot(self) -> dict[str, Any]:
        """Return aggregate health without prompts, results, or provider secrets."""
        workers = self._supervisor.snapshot()
        orchestration = self._orchestrator.capacity_snapshot()
        providers = self._orchestrator.available_providers()
        if (
            workers["consecutive_errors"]
            or orchestration["closed"]
            or (
                workers["started"]
                and not workers["stopping"]
                and workers["alive"] < workers["workers"]
            )
        ):
            status = "degraded"
        elif workers["stopping"]:
            status = "stopped" if workers["alive"] == 0 else "stopping"
        elif workers["started"]:
            status = "running"
        else:
            status = "ready"
        return {
            "authority": "OMEGA",
            "status": status,
            "execution_mode": "local",
            "capacity_policy": {
                "max_workers": self._supervisor.workers,
                "max_running_per_scope": (
                    getattr(self._supervisor.worker, "max_running_per_scope", 2)
                ),
                "scheduler": "durable_round_robin",
                "priority_range": [-1000, 1000],
            },
            "reliability_policy": {
                "max_attempts": getattr(self._supervisor.worker, "max_attempts", 3),
                "retry_base_seconds": getattr(
                    self._supervisor.worker, "retry_base_seconds", 2.0
                ),
                "retry_max_seconds": getattr(
                    self._supervisor.worker, "retry_max_seconds", 300.0
                ),
                "lease_heartbeat": "enabled",
                "cancellation": "cooperative",
                "dead_letter_store": "sqlite",
            },
            "providers": list(providers),
            "workers": workers,
            "orchestration": orchestration,
            "central_authority": self.module_inventory(),
        }
