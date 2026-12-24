"""Read-only assessment of kernel crash and service recovery state.

This manager proposes operator-reviewed recovery actions. It never mutates
execution state, restores databases, changes modules, or invokes repair handlers.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


class KernelRecoveryManager:
    """Build a bounded, read-only recovery assessment from existing evidence."""

    _PRIORITY = {
        "critical": ("P0", 100),
        "high": ("P1", 80),
        "medium": ("P2", 60),
        "low": ("P3", 40),
        "info": ("P4", 10),
    }

    def __init__(self, kernel: Any) -> None:
        self._kernel = kernel

    def assess(
        self,
        *,
        stale_after_seconds: int = 300,
        as_of: str | None = None,
    ) -> dict[str, object]:
        """Return health, stale-work and repair-plan evidence without side effects."""
        if (
            isinstance(stale_after_seconds, bool)
            or not isinstance(stale_after_seconds, int)
            or not 1 <= stale_after_seconds <= 604800
        ):
            raise ValueError("stale_after_seconds must be an integer from 1 to 604800")

        current = self._parse_time(as_of) if as_of is not None else datetime.now(timezone.utc)
        current_text = current.isoformat()
        older_than = (current - timedelta(seconds=stale_after_seconds)).isoformat()
        findings: list[dict[str, object]] = []

        try:
            health = self._kernel.health.report()
            checks = health.get("checks") if isinstance(health, dict) else None
            if not isinstance(checks, dict):
                checks = {}
                self._add(
                    findings, "high", "health_report_unavailable",
                    "Kernel health evidence is missing or malformed.",
                    "Preserve current state and investigate diagnostic availability.",
                    "manual_health_diagnostic_review",
                )
        except Exception as exc:
            health = {}
            checks = {}
            self._add(
                findings, "high", "health_report_unavailable",
                f"Kernel health assessment failed ({type(exc).__name__}).",
                "Preserve current state and investigate diagnostic availability.",
                "manual_health_diagnostic_review",
            )

        for check_name, severity, operation, description, recommendation in (
            (
                "sqlite", "critical", "preserve_database_for_verified_restore",
                "SQLite integrity check failed.",
                "Stop writes, preserve an immutable copy, and verify an independent backup "
                "before any restore.",
            ),
            (
                "audit_chain", "critical", "preserve_audit_evidence",
                "Kernel audit-chain integrity check failed.",
                "Preserve the database and external audit evidence; never rewrite or "
                "silently reset the chain.",
            ),
            (
                "module_dependencies", "high", "review_module_dependencies",
                "Module dependency consistency check failed.",
                "Review dependency state and prepare a separately approved reconciliation plan.",
            ),
            (
                "capability_grants", "high", "review_capability_grants",
                "Capability grant consistency check failed.",
                "Review orphaned grants and prepare a separately approved reconciliation plan.",
            ),
        ):
            evidence = checks.get(check_name)
            if not isinstance(evidence, dict) or not isinstance(evidence.get("ok"), bool):
                self._add(
                    findings, "high", "health_check_missing",
                    f"Required health evidence is missing for {check_name}.",
                    "Do not infer a healthy state from missing diagnostic evidence; "
                    "restore the health check and repeat the assessment.",
                    "manual_health_diagnostic_review",
                    evidence={"missing_check": check_name},
                )
            elif evidence.get("ok") is False:
                self._add(
                    findings, severity, check_name, description,
                    recommendation, operation,
                    evidence=self._bounded_evidence(evidence),
                )

        try:
            execution_counts = self._kernel.store.execution_status_counts()
            if not isinstance(execution_counts, dict):
                raise TypeError("execution status counts are malformed")
            recoverable = self._kernel.store.list_recoverable_executions(
                current_text, older_than=older_than,
            )
            if recoverable:
                self._add(
                    findings, "high", "stale_executions_detected",
                    "Queued or running executions have expired leases or stale timestamps.",
                    "Review each execution's last durable state and external process status "
                    "before manually marking it interrupted; never replay it automatically.",
                    "manual_execution_reconciliation",
                    evidence={"count": len(recoverable)},
                )
        except Exception as exc:
            execution_counts = {}
            recoverable = []
            self._add(
                findings, "high", "execution_inventory_unavailable",
                f"Execution recovery inventory failed ({type(exc).__name__}).",
                "Preserve execution records and investigate storage availability "
                "before taking action.",
                "manual_execution_inventory_review",
            )

        try:
            plans = self._kernel.store.list_repair_plans()
            recovery_plans = [
                plan for plan in plans
                if isinstance(plan, dict)
                and plan.get("status") in {"recovery_required", "integrity_error"}
            ]
            if recovery_plans:
                self._add(
                    findings, "high", "repair_plans_require_manual_recovery",
                    "One or more persisted repair plans are quarantined or require "
                    "manual recovery.",
                    "Inspect the plan digest, snapshot availability and external system "
                    "state; create a new reviewed plan only after evidence is preserved.",
                    "manual_repair_plan_reconciliation",
                    evidence={
                        "count": len(recovery_plans),
                        "integrity_error_count": sum(
                            plan.get("status") == "integrity_error" for plan in recovery_plans
                        ),
                    },
                )
            repair_plan_counts: dict[str, int] = {}
            pending_snapshot_cleanup = 0
            for plan in plans:
                if isinstance(plan, dict):
                    status = plan.get("status")
                    if isinstance(status, str):
                        repair_plan_counts[status] = repair_plan_counts.get(status, 0) + 1
                    execution = plan.get("execution")
                    if (
                        isinstance(execution, dict)
                        and execution.get("snapshot_cleanup") == "pending"
                    ):
                        pending_snapshot_cleanup += 1
            if pending_snapshot_cleanup:
                self._add(
                    findings, "medium", "snapshot_cleanup_pending",
                    "Encrypted recovery snapshots remain after completed rollback.",
                    "Review the retained ciphertext and remove it only after confirming the rollback state and retention requirements.",
                    "manual_snapshot_cleanup_review",
                    evidence={"count": pending_snapshot_cleanup},
                )
        except Exception as exc:
            repair_plan_counts = {}
            pending_snapshot_cleanup = 0
            self._add(
                findings, "high", "repair_plan_inventory_unavailable",
                f"Repair-plan inventory failed ({type(exc).__name__}).",
                "Preserve the repair-plan database and inspect it through a controlled "
                "offline procedure.",
                "manual_repair_inventory_review",
            )

        findings.sort(
            key=lambda item: (
                -int(item["priority_score"]),
                str(item["check"]),
            )
        )
        for rank, finding in enumerate(findings, start=1):
            finding["priority_rank"] = rank

        return {
            "assessment_version": "omniogen-recovery-assessment-v1",
            "as_of": current_text,
            "status": "attention_required" if findings else "clear",
            "read_only": True,
            "consistency": "best_effort_non_atomic",
            "automatic_recovery_performed": False,
            "automatic_actions_enabled": False,
            "health_status": (
                health.get("status", "unavailable")
                if isinstance(health, dict) else "unavailable"
            ),
            "execution_status_counts": execution_counts,
            "stale_execution_count": len(recoverable),
            "repair_plan_status_counts": repair_plan_counts,
            "pending_snapshot_cleanup_count": pending_snapshot_cleanup,
            "findings": findings,
            "operator_notice": (
                "This is a read-only assessment. No execution was replayed, "
                "no database was restored, "
                "and no repair handler or external process was invoked."
            ),
        }

    @staticmethod
    def _parse_time(value: str) -> datetime:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("as_of must be a timezone-aware ISO-8601 timestamp")
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise ValueError("as_of must be a timezone-aware ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("as_of must include a UTC offset")
        return parsed.astimezone(timezone.utc)

    @classmethod
    def _add(
        cls,
        findings: list[dict[str, object]],
        severity: str,
        check: str,
        title: str,
        recommendation: str,
        operation: str,
        *,
        evidence: dict[str, object] | None = None,
    ) -> None:
        priority, score = cls._PRIORITY[severity]
        findings.append({
            "check": check,
            "severity": severity,
            "priority": priority,
            "priority_score": score,
            "priority_rank": 0,
            "title": title,
            "recommendation": recommendation,
            "proposed_operation": operation,
            "requires_operator_approval": True,
            "executable": False,
            "evidence": evidence or {},
        })

    @staticmethod
    def _bounded_evidence(value: dict[str, object]) -> dict[str, object]:
        """Keep diagnostic evidence small and metadata-only."""
        result: dict[str, object] = {}
        for key in ("error", "reason", "invalid", "orphaned_modules", "ok"):
            item = value.get(key)
            if isinstance(item, (str, bool, int, float)):
                result[key] = item
            elif isinstance(item, list):
                result[key] = [str(entry)[:160] for entry in item[:20]]
        return result
