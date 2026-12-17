"""Kernel façade coordinating lifecycle, policy, persistence, events and workers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState, RegisteredModule
from worldcore.kernel.store import KernelStore

if TYPE_CHECKING:
    from worldcore.runtime.worker_supervisor import ManagedWorker, WorkerSupervisor


@dataclass(frozen=True)
class ModuleDescriptor:
    module_id: str
    version: str
    dependencies: tuple[str, ...] = ()


class Kernel:
    """Local kernel service; module registration remains declarative and inert."""

    def __init__(
        self,
        database_path: str | Path = "data/worldcore.db",
        *,
        worker_supervisor: WorkerSupervisor | None = None,
    ) -> None:
        self.registry = ModuleRegistry()
        self.policy = CapabilityPolicy()
        self.events = EventBus()
        from worldcore.runtime.worker_supervisor import WorkerSupervisor

        self.store = KernelStore(database_path)
        self.worker_supervisor = worker_supervisor or WorkerSupervisor()
        self._worker_owners: dict[str, str] = {}
        self._restore()

    def register_module(
        self, module_id: str, version: str, dependencies: tuple[str, ...] = ()
    ) -> RegisteredModule:
        entry = self.registry.register(
            ModuleDescriptor(module_id, version, dependencies), dependencies=dependencies
        )
        self.store.save_module(
            entry.module_id, entry.version, entry.state.value, entry.dependencies
        )
        self._emit(
            Event("kernel.module.registered", {"module_id": module_id, "version": version})
        )
        return entry

    def enable_module(self, module_id: str) -> RegisteredModule:
        entry = self.registry.enable(module_id)
        self._persist(entry)
        self._emit(Event("kernel.module.enabled", {"module_id": module_id}))
        return entry

    def disable_module(self, module_id: str) -> RegisteredModule:
        active_workers = [
            worker_id for worker_id, owner in self._worker_owners.items()
            if owner == module_id
        ]
        if active_workers:
            raise ValueError(
                f"stop module workers before disabling it: {', '.join(sorted(active_workers))}"
            )
        entry = self.registry.disable(module_id)
        self._persist(entry)
        self._emit(Event("kernel.module.disabled", {"module_id": module_id}))
        return entry

    def start_worker(self, module_id: str, worker_id: str) -> ManagedWorker:
        """Start a supervised worker only for an enabled, explicitly authorized module.

        This controls a worker process; it does not load or execute plugin code.
        """
        self.require_capability(module_id, "runtime.start")
        if worker_id in self._worker_owners:
            raise ValueError(f"worker is already owned by a module: {worker_id}")
        worker = self.worker_supervisor.start_worker(worker_id)
        self._worker_owners[worker_id] = module_id
        self._emit(
            Event(
                "kernel.worker.started",
                {"module_id": module_id, "worker_id": worker_id},
            )
        )
        return worker

    def stop_worker(self, module_id: str, worker_id: str, *, grace_period: float = 2.0) -> bool:
        """Stop a worker owned by the requesting module after a separate capability check."""
        self.require_capability(module_id, "runtime.stop")
        owner = self._worker_owners.get(worker_id)
        if owner is None:
            return False
        if owner != module_id:
            raise PermissionError("module does not own this worker")
        stopped = self.worker_supervisor.stop_worker(
            worker_id, grace_period=grace_period
        )
        if stopped:
            self._worker_owners.pop(worker_id, None)
            self._emit(
                Event(
                    "kernel.worker.stopped",
                    {"module_id": module_id, "worker_id": worker_id},
                )
            )
        return stopped

    def check_workers(self) -> dict[str, str]:
        """Run one explicit supervision cycle and persist its outcomes."""
        outcomes = self.worker_supervisor.check_workers()
        for worker_id, outcome in outcomes.items():
            if outcome != "healthy":
                self._emit(
                    Event(
                        "kernel.worker.supervision",
                        {
                            "module_id": self._worker_owners.get(worker_id),
                            "worker_id": worker_id,
                            "outcome": outcome,
                        },
                    )
                )
        return outcomes

    def worker_health(self) -> dict[str, dict[str, str]]:
        """Return health data for currently supervised workers."""
        return self.worker_supervisor.health_all()

    def shutdown_workers(self, *, grace_period: float = 2.0) -> dict[str, str]:
        """Stop all supervised workers during an orderly host shutdown."""
        outcomes = self.worker_supervisor.shutdown_all(grace_period=grace_period)
        for worker_id, outcome in outcomes.items():
            module_id = self._worker_owners.pop(worker_id, None)
            self._emit(
                Event(
                    "kernel.worker.shutdown",
                    {
                        "module_id": module_id,
                        "worker_id": worker_id,
                        "outcome": outcome,
                    },
                )
            )
        return outcomes

    def grant_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        changed = self.policy.grant(module_id, capability)
        if changed:
            self.store.save_grant(module_id, capability)
            self._emit(
                Event(
                    "kernel.capability.granted",
                    {"module_id": module_id, "capability": capability},
                )
            )
        return changed

    def revoke_capability(self, module_id: str, capability: str) -> bool:
        if self.registry.get(module_id) is None:
            raise KeyError(f"unknown module: {module_id}")
        if capability == "runtime.stop" and any(
            owner == module_id for owner in self._worker_owners.values()
        ):
            raise ValueError("cannot revoke runtime.stop while module workers are active")
        changed = self.policy.revoke(module_id, capability)
        if changed:
            self.store.delete_grant(module_id, capability)
            self._emit(
                Event(
                    "kernel.capability.revoked",
                    {"module_id": module_id, "capability": capability},
                )
            )
        return changed

    def unregister_module(self, module_id: str) -> RegisteredModule:
        if any(
            item["plugin_id"] == module_id for item in self.store.list_plugin_manifests()
        ):
            raise ValueError("unregister plugin modules through the Plugin Engine")
        if any(owner == module_id for owner in self._worker_owners.values()):
            raise ValueError("stop module workers before unregistering it")
        entry = self.registry.unregister(module_id)
        self.policy.revoke_all(module_id)
        self.store.delete_module(module_id)
        self._emit(Event("kernel.module.unregistered", {"module_id": module_id}))
        return entry

    def require_capability(self, module_id: str, capability: str) -> None:
        """Authorize an operation only for an enabled module with an explicit grant."""
        entry = self.registry.get(module_id)
        if entry is None:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "unknown_module"},
                )
            )
            raise PermissionError(f"unknown module: {module_id}")
        if entry.state is not ModuleState.ENABLED:
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "module_not_enabled"},
                )
            )
            raise PermissionError(f"module is not enabled: {module_id}")
        if not self.policy.is_allowed(module_id, capability):
            self._emit(
                Event(
                    "kernel.capability.denied",
                    {"module_id": module_id, "capability": capability, "reason": "grant_missing"},
                )
            )
            raise PermissionError(f"capability not granted: {capability}")
        self._emit(
            Event(
                "kernel.capability.authorized",
                {"module_id": module_id, "capability": capability},
            )
        )

    def list_modules(self) -> list[RegisteredModule]:
        return self.registry.list_modules()

    def list_capabilities(self, module_id: str | None = None) -> dict[str, list[str]]:
        return self.policy.list_grants(module_id)

    def record_event(self, name: str, payload: dict[str, object]) -> None:
        self._emit(Event(name, payload))

    def list_events(self, limit: int = 100) -> list[dict[str, object]]:
        return self.store.list_events(limit)

    def _emit(self, event: Event) -> None:
        self.store.append_event(
            event.event_id,
            event.name,
            event.payload,
            event.occurred_at.isoformat(),
        )
        self.events.publish(event)

    def _persist(self, entry: RegisteredModule) -> None:
        self.store.save_module(
            entry.module_id, entry.version, entry.state.value, entry.dependencies
        )

    def _restore(self) -> None:
        saved = self.store.list_modules()
        for item in saved:
            self.registry.register(
                ModuleDescriptor(item["module_id"], item["version"], item["dependencies"]),
                dependencies=item["dependencies"],
            )
        pending = {item["module_id"]: item for item in saved}
        while pending:
            progressed = False
            for module_id, item in tuple(pending.items()):
                dependencies = item["dependencies"]
                if item["state"] == "enabled" and any(
                    self.registry.get(dependency).state is not ModuleState.ENABLED
                    for dependency in dependencies
                ):
                    continue
                try:
                    state = ModuleState(item["state"])
                    self.registry.restore(module_id, state)
                except ValueError:
                    continue
                pending.pop(module_id)
                progressed = True
            if not progressed:
                raise RuntimeError("Persisted kernel module states contain invalid dependencies")
        for module_id, capability in self.store.list_grants():
            if self.registry.get(module_id) is not None:
                self.policy.grant(module_id, capability)
