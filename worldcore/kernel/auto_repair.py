"""Conservative, auditable kernel self-repair.

Only repairs that reduce privilege without changing operator policy are automatic.
All other findings remain visible for an administrator to resolve.
"""
from __future__ import annotations

from typing import Any

from worldcore.kernel.events import Event


class KernelAutoRepair:
    """Plan and apply narrowly allow-listed, idempotent kernel repairs."""

    def __init__(self, kernel: Any) -> None:
        self.kernel = kernel

    def plan(self) -> dict[str, object]:
        """Return safe repair candidates without changing persistent state."""
        health = self.kernel.health.report()
        orphaned = health.get("checks", {}).get("capability_grants", {}).get(
            "orphaned_modules", []
        )
        candidates = [
            {"action": "remove_orphaned_capability_grants", "module_id": module_id}
            for module_id in sorted(set(orphaned))
        ]
        return {
            "status": "repairable" if candidates else "no_safe_repairs",
            "candidates": candidates,
            "health": health,
        }

    def repair(self) -> dict[str, object]:
        """Apply safe repairs, audit each change, then run diagnostics again.

        The only automatic mutation currently allowed is deletion of persisted
        capability grants whose module no longer exists. This can only remove
        authority; it never grants permissions or changes administrator policy.
        """
        plan = self.plan()
        repaired: list[dict[str, str]] = []
        failed: list[dict[str, str]] = []
        candidate_modules = {
            item["module_id"] for item in plan["candidates"]
        }
        for module_id, capability in self.kernel.store.list_grants():
            if module_id not in candidate_modules:
                continue
            try:
                event = Event(
                    "kernel.auto_repair.orphaned_capability_grant_removed",
                    {"module_id": module_id, "capability": capability},
                )
                removed = self.kernel.store.remove_orphaned_grant_with_audit(
                    module_id, capability, event_id=event.event_id,
                    occurred_at=event.occurred_at.isoformat(),
                )
                if removed:
                    repaired.append({"module_id": module_id, "capability": capability})
                    try:
                        self.kernel.events.publish(event)
                    except Exception as dispatch_error:
                        failed.append(
                            {"module_id": module_id, "capability": capability,
                             "error": "event_dispatch:" + type(dispatch_error).__name__}
                        )
            except Exception as exc:
                failed.append(
                    {"module_id": module_id, "capability": capability,
                     "error": type(exc).__name__}
                )

        after = self.kernel.health.report()
        remaining = after.get("checks", {}).get("capability_grants", {}).get(
            "orphaned_modules", []
        )
        return {
            "status": "repaired" if repaired and not remaining and not failed
                     else "partial" if repaired or failed
                     else "no_safe_repairs",
            "repaired": repaired,
            "failed": failed,
            "manual_review_required": not bool(after.get("ok")),
            "remaining_orphaned_modules": remaining,
            "health_before": plan["health"],
            "health_after": after,
        }
