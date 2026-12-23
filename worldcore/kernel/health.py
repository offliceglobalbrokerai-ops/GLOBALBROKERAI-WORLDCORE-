"""Read-only local kernel diagnostics."""
from __future__ import annotations

from typing import Any

from worldcore.kernel.registry import ModuleState
import json
import os


def _sandbox_execution_readiness(raw_launcher: str, *, platform: str = os.name) -> dict[str, object]:
    """Describe verifiable readiness without equating argv config with isolation."""
    try:
        launcher = json.loads(raw_launcher) if raw_launcher else []
        valid = (
            isinstance(launcher, list)
            and bool(launcher)
            and all(isinstance(item, str) and item.strip() for item in launcher)
        )
    except (ValueError, TypeError):
        launcher = []
        valid = False
    configured = bool(launcher)
    reviewed = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_REVIEWED", "").strip().lower() in {
        "1", "true", "yes",
    }
    return {
        "ok": False,
        "mode": (
            "external_launcher_reviewed_but_unverified" if valid and reviewed
            else "external_launcher_unverified" if valid else "disabled"
        ),
        "sandbox_launcher_configured": configured,
        "sandbox_launcher_config_valid": valid,
        "sandbox_launcher_operator_reviewed": reviewed,
        "os_isolation_verified": False,
        "cpu_memory_enforcement_verified": False,
        "process_tree_containment": "posix_process_group_only" if platform == "posix" else "not_provided",
        "reason": "os_isolation_not_attested" if valid else "launcher_missing_or_invalid",
        "note": "Launcher configuration alone cannot verify OS isolation or CPU, memory, filesystem, network and process controls.",
    }


class KernelHealthMonitor:
    def __init__(self, kernel: Any) -> None:
        self.kernel = kernel

    def report(self) -> dict[str, object]:
        checks: dict[str, dict[str, object]] = {}
        try:
            storage = self.kernel.store.integrity_check()
            checks["sqlite"] = {"ok": bool(storage["ok"]), **storage}
        except Exception as exc:
            checks["sqlite"] = {"ok": False, "error": type(exc).__name__}

        modules = self.kernel.list_modules()
        invalid_dependencies: list[str] = []
        for module in modules:
            for dependency in module.dependencies:
                target = self.kernel.registry.get(dependency)
                if target is None or (
                    module.state is ModuleState.ENABLED and target.state is not ModuleState.ENABLED
                ):
                    invalid_dependencies.append(f"{module.module_id}:{dependency}")
        checks["module_dependencies"] = {
            "ok": not invalid_dependencies,
            "invalid": invalid_dependencies,
        }

        grants = self.kernel.list_capabilities()
        module_ids = {module.module_id for module in modules}
        orphaned = sorted(module_id for module_id in grants if module_id not in module_ids)
        checks["capability_grants"] = {"ok": not orphaned, "orphaned_modules": orphaned}
        checks["event_bus"] = {
            "ok": True,
            "subscribers": self.kernel.events.subscriber_count(),
            "mode": "in_process_synchronous",
        }
        resource_snapshot = self.kernel.resources.snapshot()
        checks["resource_accounting"] = {
            "ok": True,
            "accounting_only": resource_snapshot["accounting_only"],
            "enforced_by_os": resource_snapshot["enforced_by_os"],
            "active_reservations": resource_snapshot["active_reservations"],
        }
        execution = _sandbox_execution_readiness(
            os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
        )
        if not execution["sandbox_launcher_configured"]:
            # An intentionally disabled optional sandbox does not make the
            # local metadata kernel unhealthy; execution remains explicitly unavailable.
            execution["mode"] = "metadata_only"
        checks["execution"] = execution
        try:
            audit = self.kernel.audit_integrity()
            checks["audit_chain"] = audit
        except Exception as exc:
            checks["audit_chain"] = {"ok": False, "error": type(exc).__name__}
        # Execution readiness is reported separately: a missing optional
        # sandbox blocks plugin execution, not core metadata and governance.
        ok = all(
            bool(item["ok"])
            for name, item in checks.items()
            if name != "execution"
        )
        return {"status": "healthy" if ok else "degraded", "ok": ok, "checks": checks}
