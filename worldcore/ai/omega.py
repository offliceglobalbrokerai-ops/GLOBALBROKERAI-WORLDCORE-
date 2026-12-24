"""OMEGA local control plane for the AI task workforce.

OMEGA is the explicit lifecycle authority for the local worker fleet. It does
not choose providers, execute arbitrary tools, or start background work during
application construction.
"""
from __future__ import annotations

from threading import RLock
from typing import Any

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.supervisor import TaskWorkerSupervisor
from worldcore.ai.worker import TaskWorker


class OMEGAControlPlane:
    """Coordinate worker lifecycle and expose a privacy-safe operational view."""

    def __init__(
        self,
        worker: TaskWorker,
        orchestrator: AIOrchestrator,
        *,
        workers: int = 1,
        poll_interval: float = 2.0,
    ) -> None:
        self._orchestrator = orchestrator
        self._supervisor = TaskWorkerSupervisor(
            worker, workers=workers, poll_interval=poll_interval
        )
        self._lock = RLock()
        self._kernel: Any | None = None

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

    def enable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate an authorized-by-caller lifecycle transition through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.enable_module(module_id)
            return {
                "authority": "OMEGA",
                "module_id": entry.module_id,
                "version": entry.version,
                "state": entry.state.value,
            }

    def disable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate a dependency-safe module disable through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.disable_module(module_id)
            return {
                "authority": "OMEGA",
                "module_id": entry.module_id,
                "version": entry.version,
                "state": entry.state.value,
            }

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
