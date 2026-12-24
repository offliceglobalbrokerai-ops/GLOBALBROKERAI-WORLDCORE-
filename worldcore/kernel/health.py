"""Read-only local kernel diagnostics with fail-closed component reporting."""
from __future__ import annotations

import json
import os
from typing import Any, Callable

from worldcore.kernel.registry import ModuleState


def _failed_check(exc: Exception) -> dict[str, object]:
    """Return a stable, non-sensitive failure record."""
    return {"ok": False, "error": type(exc).__name__}


def _sandbox_execution_readiness(
    raw_launcher: str, *, platform: str = os.name
) -> dict[str, object]:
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
        "process_tree_containment": (
            "posix_process_group_only" if platform == "posix" else "not_provided"
        ),
        "reason": "os_isolation_not_attested" if valid else "launcher_missing_or_invalid",
        "note": (
            "Launcher configuration alone cannot verify OS isolation or CPU, memory, "
            "filesystem, network and process controls."
        ),
    }


class KernelHealthMonitor:
    """Collect independent health checks; one broken subsystem must not hide others."""

    def __init__(self, kernel: Any) -> None:
        self.kernel = kernel

    def _check(self, name: str, callback: Callable[[], dict[str, object]]) -> dict[str, object]:
        try:
            return callback()
        except Exception as exc:
            return _failed_check(exc)

    def report(self) -> dict[str, object]:
        checks: dict[str, dict[str, object]] = {}

        def check_storage() -> dict[str, object]:
            storage = self.kernel.store.integrity_check()
            return {"ok": storage.get("ok") is True, **storage}

        checks["sqlite"] = self._check("sqlite", check_storage)

        modules: list[Any] = []
        modules_available = True

        def load_modules() -> dict[str, object]:
            nonlocal modules, modules_available
            modules = self.kernel.list_modules()
            return {"ok": True, "count": len(modules)}

        checks["module_registry"] = self._check("module_registry", load_modules)
        modules_available = checks["module_registry"]["ok"] is True

        def check_dependencies() -> dict[str, object]:
            if not modules_available:
                return {"ok": False, "invalid": [], "reason": "module_registry_unavailable"}
            invalid: list[str] = []
            for module in modules:
                for dependency in module.dependencies:
                    target = self.kernel.registry.get(dependency)
                    if target is None or (
                        module.state is ModuleState.ENABLED
                        and target.state is not ModuleState.ENABLED
                    ):
                        invalid.append(f"{module.module_id}:{dependency}")
            return {"ok": not invalid, "invalid": invalid}

        checks["module_dependencies"] = self._check(
            "module_dependencies", check_dependencies
        )

        def check_capabilities() -> dict[str, object]:
            grants = self.kernel.list_capabilities()
            module_ids = {module.module_id for module in modules}
            orphaned = sorted(
                module_id for module_id in grants if module_id not in module_ids
            )
            return {"ok": not orphaned, "orphaned_modules": orphaned}

        checks["capability_grants"] = self._check(
            "capability_grants", check_capabilities
        )

        def check_event_bus() -> dict[str, object]:
            return {
                "ok": True,
                "subscribers": self.kernel.events.subscriber_count(),
                "mode": "in_process_synchronous",
            }

        checks["event_bus"] = self._check("event_bus", check_event_bus)

        def check_resources() -> dict[str, object]:
            snapshot = self.kernel.resources.snapshot()
            return {
                "ok": True,
                "accounting_only": snapshot["accounting_only"],
                "enforced_by_os": snapshot["enforced_by_os"],
                "active_reservations": snapshot["active_reservations"],
            }

        checks["resource_accounting"] = self._check(
            "resource_accounting", check_resources
        )

        execution = _sandbox_execution_readiness(
            os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
        )
        if not execution["sandbox_launcher_configured"]:
            # Metadata-only operation is healthy; plugin execution remains unavailable.
            execution["mode"] = "metadata_only"
        checks["execution"] = execution

        checks["audit_chain"] = self._check(
            "audit_chain", self.kernel.audit_integrity
        )

        # A missing optional sandbox blocks plugin execution, not metadata/governance.
        # All other checks fail closed, including failures while collecting diagnostics.
        ok = all(
            item.get("ok") is True
            for name, item in checks.items()
            if name != "execution"
        )
        return {
            "status": "healthy" if ok else "degraded",
            "ok": ok,
            "checks": checks,
        }
