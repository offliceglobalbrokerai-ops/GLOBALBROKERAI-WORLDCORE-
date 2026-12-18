"""Read-only local kernel diagnostics."""
from __future__ import annotations

from typing import Any

from worldcore.kernel.registry import ModuleState
import json
import os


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
        try:
            raw_launcher = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
            launcher = json.loads(raw_launcher) if raw_launcher else []
            sandbox_configured = bool(launcher)
            sandbox_config_valid = isinstance(launcher, list) and bool(launcher) and all(isinstance(item, str) and item for item in launcher)
        except (ValueError, TypeError):
            sandbox_configured = False
            sandbox_config_valid = False
        checks["execution"] = {
            "ok": sandbox_config_valid,
            "mode": "external_launcher" if sandbox_configured and sandbox_config_valid else "disabled",
            "sandbox_launcher_configured": sandbox_configured,
            "note": "A configured launcher is not proof of OS isolation; the kernel process does not execute plugin code directly.",
        }
        try:
            audit = self.kernel.audit_integrity()
            checks["audit_chain"] = audit
        except Exception as exc:
            checks["audit_chain"] = {"ok": False, "error": type(exc).__name__}
        ok = all(bool(item["ok"]) for item in checks.values())
        return {"status": "healthy" if ok else "degraded", "ok": ok, "checks": checks}
