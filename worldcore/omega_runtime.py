"""Adaptive OMEGA runtime lifecycle and command-line diagnostics.

The runtime coordinates the host process. It does not claim that all OMEGA
subfunctions are implemented or production-ready, and it does not execute
plugins, shell commands, or external integrations.
"""
from __future__ import annotations

import argparse
import json
import threading
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from worldcore.omega_platform import RuntimeEnvironment, detect_environment


class RuntimeState(str, Enum):
    STOPPED = "stopped"
    READY = "ready"
    RUNNING = "running"
    FAILED = "failed"


class ResourceProfileName(str, Enum):
    MINIMUM = "minimum"
    STANDARD = "standard"
    PERFORMANCE = "performance"
    SERVER = "server"


@dataclass(frozen=True)
class ResourceProfile:
    name: ResourceProfileName
    max_workers: int
    max_concurrent_tasks: int
    memory_budget_bytes: int | None
    rationale: str

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["name"] = self.name.value
        return result


def choose_resource_profile(environment: RuntimeEnvironment) -> ResourceProfile:
    total = environment.memory_total_bytes
    cpu = max(1, environment.cpu_count)
    if total is not None and total < 3 * 1024**3:
        name, workers, tasks = ResourceProfileName.MINIMUM, 1, 1
        rationale = "Low-memory host; serialize work and keep concurrency minimal."
    elif total is not None and total < 8 * 1024**3:
        name, workers, tasks = ResourceProfileName.STANDARD, min(cpu, 2), 2
        rationale = "Constrained host; use bounded local concurrency."
    elif cpu >= 8 and total is not None and total >= 16 * 1024**3:
        name, workers, tasks = ResourceProfileName.SERVER, min(cpu, 8), min(cpu * 2, 16)
        rationale = "Server-class capacity detected; concurrency remains capped."
    elif cpu >= 4 and total is not None and total >= 8 * 1024**3:
        name, workers, tasks = ResourceProfileName.PERFORMANCE, min(cpu, 4), min(cpu * 2, 8)
        rationale = "Higher-capacity host; use bounded parallel work."
    else:
        name, workers, tasks = ResourceProfileName.STANDARD, min(cpu, 2), 2
        rationale = "Conservative standard profile; resource data is incomplete or moderate."

    budget = int(total * 0.35) if total is not None else None
    return ResourceProfile(name, workers, tasks, budget, rationale)


class OmegaRuntime:
    """Small explicit lifecycle wrapper around an already-created OMEGA control plane.

    start() performs read-only health/catalog checks. It does not start background
    workers, enable modules, execute subfunctions, or bypass OMEGA authorization.
    """

    def __init__(self, environment: RuntimeEnvironment | None = None) -> None:
        self.environment = environment or detect_environment()
        self.profile = choose_resource_profile(self.environment)
        self._state = RuntimeState.STOPPED
        self._last_error: str | None = None
        self._lock = threading.RLock()

    @property
    def state(self) -> RuntimeState:
        with self._lock:
            return self._state

    def inspect(self) -> dict[str, Any]:
        with self._lock:
            return {
                "runtime": "omega-universal-runtime",
                "runtime_version": "0.1.0",
                "state": self._state.value,
                "environment": self.environment.to_dict(),
                "resource_profile": self.profile.to_dict(),
                "last_error": self._last_error,
                "execution_scope": "lifecycle_and_diagnostics_only",
                "production_ready": False,
            }

    def start(self, control_plane: Any) -> dict[str, Any]:
        """Perform a constant-time authority check; defer full diagnostics until requested."""
        with self._lock:
            kernel = getattr(control_plane, "kernel", None)
            registry = getattr(kernel, "registry", None)
            module_id = getattr(control_plane, "module_id", None)
            getter = getattr(registry, "get", None)
            if not isinstance(module_id, str) or not callable(getter):
                raise TypeError("an initialized OMEGA control plane with a module registry is required")
            try:
                authority = getter(module_id)
                state = getattr(getattr(authority, "state", None), "value", None)
                if state != "enabled":
                    raise RuntimeError("OMEGA control authority is not enabled")
                self._state = RuntimeState.READY
                self._last_error = None
                return {
                    "state": self._state.value,
                    "authority": "enabled",
                    "diagnostics": "deferred_until_requested",
                    "profile": self.profile.to_dict(),
                }
            except Exception as exc:
                self._state = RuntimeState.FAILED
                self._last_error = type(exc).__name__
                raise

    def stop(self) -> dict[str, str]:
        with self._lock:
            self._state = RuntimeState.STOPPED
            self._last_error = None
            return {"state": self._state.value}


def main() -> None:
    parser = argparse.ArgumentParser(description="OMEGA Universal Runtime diagnostics")
    parser.add_argument("command", choices=("inspect", "profile"), nargs="?", default="inspect")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()
    runtime = OmegaRuntime()
    payload = runtime.inspect()
    if args.command == "profile":
        payload = payload["resource_profile"]
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("OMEGA Universal Runtime")
        if args.command == "profile":
            print(f"Profile: {payload['name']}")
            print(f"Workers: {payload['max_workers']}")
            print(f"Concurrent tasks: {payload['max_concurrent_tasks']}")
            print(payload["rationale"])
        else:
            env = payload["environment"]
            profile = payload["resource_profile"]
            print(f"Host: {env['os_name']} / {env['architecture']}")
            print(f"Python: {env['python_version']}; CPU cores: {env['cpu_count']}")
            print(f"Profile: {profile['name']}")
            print("State: stopped (diagnostics do not start OMEGA)")
