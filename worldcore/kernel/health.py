"""Read-only local kernel diagnostics."""
from __future__ import annotations

import json
import os
from typing import Any

from worldcore.kernel.readiness import evaluate_production_readiness
from worldcore.kernel.registry import ModuleState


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
        try:
            raw_launcher = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
            launcher = json.loads(raw_launcher) if raw_launcher else []
            sandbox_configured = bool(launcher)
            sandbox_config_valid = isinstance(launcher, list) and all(
                isinstance(item, str) and item for item in launcher
            )
        except (ValueError, TypeError):
            sandbox_configured = False
            sandbox_config_valid = False
        checks["execution"] = {
            # Kernel health describes the local control plane. Plugin execution is
            # deliberately unavailable until an independently trusted host verifier
            # proves OS isolation; launcher syntax alone is never readiness evidence.
            "ok": sandbox_config_valid,
            "mode": "metadata_only",
            "availability": "unavailable",
            "execution_enabled": False,
            "enforcement": "unverified",
            "sandbox_launcher_configured": sandbox_configured,
            "note": (
                "Plugin execution is disabled; a configured launcher is not "
                "proof of OS isolation."
            ),
        }
        try:
            audit = self.kernel.audit_integrity()
            checks["audit_chain"] = audit
        except Exception as exc:
            checks["audit_chain"] = {"ok": False, "error": type(exc).__name__}
        ok = all(bool(item["ok"]) for item in checks.values())
        production = evaluate_production_readiness()
        return {
            "status": "healthy" if ok else "degraded",
            "ok": ok,
            "checks": checks,
            "production_readiness": production,
        }
