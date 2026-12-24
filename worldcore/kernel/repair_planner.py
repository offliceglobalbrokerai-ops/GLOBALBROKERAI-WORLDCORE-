"""Approval-gated repair planning with explicit backup and rollback adapters.

The planner never infers executable code from diagnostic evidence. Operations must
be registered by trusted application code and provide backup, apply, verify and
rollback callables. Plan and approval metadata is durable; recovery snapshots are stored as ciphertext only when a trusted authenticated-
encryption codec is configured.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from threading import RLock
from typing import Any, Callable
from uuid import uuid4

from worldcore.kernel.prioritization import KernelFindingPrioritizer


_SNAPSHOT_RESTORE_FAILED = object()


@dataclass(frozen=True)
class RepairHandler:
    """Trusted, allowlisted implementation for one repair operation."""

    backup: Callable[[dict[str, object]], object]
    apply: Callable[[dict[str, object]], object]
    verify: Callable[[dict[str, object]], bool]
    rollback: Callable[[object, dict[str, object]], object]


class KernelRepairPlanner:
    """Create reviewable plans and execute only explicitly approved allowlisted work."""

    _SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}
    _MINIMUM_SEVERITY = {
        "sqlite": "critical",
        "audit_chain": "critical",
        "module_dependencies": "high",
        "capability_grants": "high",
    }
    _PROPOSALS = {
        "sqlite": ("database_recovery_review", "critical", False),
        "audit_chain": ("audit_chain_recovery_review", "critical", False),
        "module_dependencies": ("module_dependency_reconciliation", "high", False),
        "capability_grants": ("orphaned_grant_reconciliation", "high", False),
        "execution": ("sandbox_readiness_review", "medium", False),
    }

    def __init__(self, kernel: Any, snapshot_codec: Any | None = None) -> None:
        self._kernel = kernel
        if snapshot_codec is not None and (
            not callable(getattr(snapshot_codec, "seal", None))
            or not callable(getattr(snapshot_codec, "open", None))
        ):
            raise TypeError("snapshot_codec must provide callable seal and open methods")
        self._snapshot_codec = snapshot_codec
        self._prioritizer = KernelFindingPrioritizer()
        self._handlers: dict[str, RepairHandler] = {}
        self._plans: dict[str, dict[str, object]] = {}
        self._snapshots: dict[str, object] = {}
        self._lock = RLock()
        for stored_plan in self._kernel.store.list_repair_plans():
            plan_id = stored_plan.get("plan_id")
            if not isinstance(plan_id, str) or not plan_id:
                continue
            if stored_plan.get("plan_digest") != self._digest(stored_plan):
                stored_plan["status"] = "integrity_error"
                stored_plan["execution"] = {
                    **(stored_plan.get("execution") or {}),
                    "recovery_note": (
                        "Persisted plan content does not match its approval digest. "
                        "All plan actions are blocked."
                    ),
                }
                self._persist_plan(stored_plan)
            else:
                availability_changed = False
                for proposal in stored_plan.get("proposals", []):
                    if not isinstance(proposal, dict):
                        continue
                    if proposal.get("executable") or proposal.get("reversible"):
                        availability_changed = True
                    proposal["executable"] = False
                    proposal["reversible"] = False
                    proposal["execution_note"] = (
                        "No trusted repair handler is registered in this process; "
                        "create and review a new plan after handler registration."
                    )
                status = stored_plan.get("status")
                if status in {
                    "executing", "rolling_back", "execution_failed", "rollback_failed"
                }:
                    stored_plan["status"] = "recovery_required"
                    stored_plan["execution"] = {
                        **(stored_plan.get("execution") or {}),
                        "rollback": "manual_recovery_required",
                        "recovery_note": (
                            "The process restarted during an uncertain repair transition. "
                            "Automatic retry and rollback are blocked."
                        ),
                    }
                    availability_changed = True
                elif status == "applied":
                    restored = self._restore_snapshot(stored_plan)
                    if restored is _SNAPSHOT_RESTORE_FAILED:
                        stored_plan["status"] = "recovery_required"
                        stored_plan["execution"] = {
                            **(stored_plan.get("execution") or {}),
                            "rollback": "snapshot_unavailable",
                            "recovery_note": (
                                "No usable encrypted recovery snapshot is available. "
                                "Manual recovery is required."
                            ),
                        }
                        availability_changed = True
                if availability_changed:
                    self._persist_plan(stored_plan)
            self._plans[plan_id] = stored_plan

    def register_handler(self, operation: str, handler: RepairHandler) -> None:
        """Register trusted application code; never accept handlers from API input."""
        if operation not in {item[0] for item in self._PROPOSALS.values()}:
            raise ValueError("repair operation is not in the built-in allowlist")
        if not isinstance(handler, RepairHandler):
            raise TypeError("handler must be a RepairHandler")
        with self._lock:
            self._handlers[operation] = handler

    def create_plan(self, diagnostic: dict[str, object] | None = None) -> dict[str, object]:
        """Build a bounded plan from a Self-Doctor report; performs no mutations."""
        report = diagnostic if diagnostic is not None else self._kernel.self_doctor.diagnose()
        if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
            raise ValueError("diagnostic report must contain a findings list")
        findings = []
        for original in report["findings"]:
            if not isinstance(original, dict):
                continue
            finding = dict(original)
            check = str(finding.get("check", ""))
            minimum = self._MINIMUM_SEVERITY.get(check)
            if minimum is not None:
                reported = finding.get("severity")
                normalized = reported.lower() if isinstance(reported, str) else ""
                if (
                    normalized not in self._SEVERITY_ORDER
                    or self._SEVERITY_ORDER[normalized] < self._SEVERITY_ORDER[minimum]
                ):
                    finding["reported_severity"] = reported
                    finding["severity"] = minimum
                    finding["priority_floor_applied"] = True
            findings.append(finding)
        ranked_findings = self._prioritizer.prioritize(findings)
        proposals = []
        for finding in ranked_findings:
            check = finding.get("check")
            proposal = self._PROPOSALS.get(str(check))
            if proposal is None:
                continue
            operation, risk, _ = proposal
            proposals.append({
                "finding": str(check),
                "severity": str(finding.get("severity", "unknown")),
                "priority": str(finding.get("priority", "P1")),
                "priority_score": int(finding.get("priority_score", 80)),
                "priority_rank": int(finding.get("priority_rank", len(proposals) + 1)),
                "priority_reason": (
                    str(finding.get("priority_reason", ""))
                    + (
                        f" Minimum severity floor for {check} is "
                        f"{self._MINIMUM_SEVERITY[check]}."
                        if finding.get("priority_floor_applied")
                        else ""
                    )
                ),
                "priority_floor_applied": bool(finding.get("priority_floor_applied", False)),
                "reported_severity": str(
                    finding.get("reported_severity", finding.get("severity", "unknown"))
                ),
                "priority_model": str(finding.get("priority_model", "fixed-severity-v1")),
                "operation": operation,
                "risk": risk,
                "reversible": operation in self._handlers,
                "executable": operation in self._handlers,
                "requires_approval": True,
                "recommendation": str(finding.get("recommendation", ""))[:1000],
                "execution_note": (
                    "Trusted repair adapter is registered."
                    if operation in self._handlers
                    else "No reviewed repair adapter is registered; manual recovery only."
                ),
            })
        plan_id = str(uuid4())
        body = {
            "plan_id": plan_id,
            "status": "pending_approval",
            "diagnostic_status": str(report.get("status", "unknown")),
            "proposals": proposals,
            "approval": None,
            "execution": None,
        }
        body["plan_digest"] = self._digest(body)
        with self._lock:
            self._plans[plan_id] = body
            self._persist_plan(body)
        self._kernel.record_event(
            "kernel.repair.plan_created",
            {"plan_id": plan_id, "proposal_count": len(proposals),
             "plan_digest": body["plan_digest"]},
        )
        return deepcopy(body)

    def get_plan(self, plan_id: str) -> dict[str, object] | None:
        with self._lock:
            plan = self._plans.get(plan_id)
            return deepcopy(plan) if plan is not None else None

    def approve(
        self, plan_id: str, *, approver_id: str, plan_digest: str,
    ) -> dict[str, object]:
        """Approve the exact reviewed plan; approval is bound to its digest."""
        if not isinstance(approver_id, str) or not approver_id.strip() or len(approver_id) > 128:
            raise ValueError("approver_id must be a non-empty identifier of at most 128 characters")
        with self._lock:
            plan = self._require_plan(plan_id)
            self._assert_plan_integrity(plan)
            if plan["status"] != "pending_approval":
                raise ValueError("only a pending plan can be approved")
            if not isinstance(plan_digest, str) or plan_digest != plan["plan_digest"]:
                raise ValueError("plan digest mismatch; review the current plan again")
            plan["approval"] = {"approver_id": approver_id, "plan_digest": plan_digest}
            plan["status"] = "approved"
            self._persist_plan(plan)
            approved = deepcopy(plan)
        self._kernel.record_event(
            "kernel.repair.plan_approved",
            {"plan_id": plan_id, "approver_id": approver_id, "plan_digest": plan_digest},
            actor_id=approver_id,
        )
        return approved

    def execute(self, plan_id: str, *, approver_id: str) -> dict[str, object]:
        """Execute a single approved proposal with backup, verification and compensation."""
        with self._lock:
            plan = self._require_plan(plan_id)
            self._assert_plan_integrity(plan)
            approval = plan.get("approval")
            if plan["status"] != "approved" or not isinstance(approval, dict):
                raise ValueError("plan must be explicitly approved before execution")
            if approval.get("approver_id") != approver_id:
                raise PermissionError("execution actor does not match the approving operator")
            executable = [p for p in plan["proposals"] if p["executable"]]
            if len(executable) != 1 or len(plan["proposals"]) != 1:
                raise ValueError("execution requires exactly one proposal with a reviewed handler")
            proposal = executable[0]
            handler = self._handlers.get(str(proposal["operation"]))
            if handler is None:
                raise ValueError("reviewed repair handler is no longer registered")
            operation_context = {
                "plan_id": plan_id,
                "operation": proposal["operation"],
                "finding": proposal["finding"],
            }
            plan["status"] = "executing"
            self._persist_plan(plan)
        snapshot = None
        backup_completed = False
        try:
            snapshot = handler.backup(operation_context)
            backup_completed = True
            self._snapshots[plan_id] = snapshot
            snapshot_metadata = {"storage": "process_memory"}
            if self._snapshot_codec is not None:
                ciphertext = self._snapshot_codec.seal(snapshot, operation_context)
                if not isinstance(ciphertext, bytes) or not ciphertext:
                    raise TypeError("snapshot codec seal() must return non-empty bytes")
                digest = self._kernel.store.save_repair_snapshot(
                    plan_id, ciphertext, datetime.now(timezone.utc).isoformat(),
                )
                snapshot_metadata = {
                    "storage": "encrypted_sqlite",
                    "ciphertext_sha256": digest,
                }
            result = handler.apply(operation_context)
            json.dumps(result, sort_keys=True, allow_nan=False)
            if handler.verify(operation_context):
                with self._lock:
                    plan["status"] = "applied"
                    plan["execution"] = {
                        "result": result,
                        "verified": True,
                        "rollback": "available",
                        "snapshot": snapshot_metadata,
                    }
                    self._persist_plan(plan)
                    applied = deepcopy(plan)
                self._kernel.record_event(
                    "kernel.repair.execution_verified",
                    {"plan_id": plan_id, "operation": proposal["operation"]},
                    actor_id=approver_id,
                )
                return applied
            raise RuntimeError("post-repair verification failed")
        except Exception as exc:
            rollback_status = "not_available"
            if backup_completed:
                try:
                    handler.rollback(snapshot, operation_context)
                    rollback_status = "completed"
                except Exception:
                    rollback_status = "failed"
            with self._lock:
                plan["status"] = (
                    "rolled_back"
                    if rollback_status == "completed"
                    else "execution_failed"
                )
                plan["execution"] = {
                    "verified": False,
                    "error_type": type(exc).__name__,
                    "rollback": rollback_status,
                }
                self._persist_plan(plan)
                failed = deepcopy(plan)
            if rollback_status == "completed":
                cleanup_status = self._cleanup_snapshot(plan_id)
                with self._lock:
                    plan["execution"]["snapshot_cleanup"] = cleanup_status
                    self._persist_plan(plan)
                    failed = deepcopy(plan)
            self._kernel.record_event(
                "kernel.repair.execution_failed",
                {"plan_id": plan_id, "error_type": type(exc).__name__,
                 "rollback": rollback_status},
                actor_id=approver_id,
            )
            return failed

    def rollback(self, plan_id: str, *, approver_id: str) -> dict[str, object]:
        """Compensate a verified repair; requires the original approving operator."""
        with self._lock:
            plan = self._require_plan(plan_id)
            self._assert_plan_integrity(plan)
            approval = plan.get("approval")
            if plan["status"] != "applied" or not isinstance(approval, dict):
                raise ValueError("only an applied plan can be rolled back")
            if approval.get("approver_id") != approver_id:
                raise PermissionError("rollback actor does not match the approving operator")
            proposal = plan["proposals"][0]
            handler = self._handlers.get(str(proposal["operation"]))
            if handler is None or plan_id not in self._snapshots:
                raise ValueError("rollback snapshot or trusted handler is unavailable")
            snapshot = self._snapshots[plan_id]
            context = {"plan_id": plan_id, "operation": proposal["operation"],
                       "finding": proposal["finding"]}
            plan["status"] = "rolling_back"
            self._persist_plan(plan)
        try:
            handler.rollback(snapshot, context)
            with self._lock:
                plan["status"] = "rolled_back"
                plan["execution"] = {**(plan.get("execution") or {}), "rollback": "completed"}
                self._persist_plan(plan)
            cleanup_status = self._cleanup_snapshot(plan_id)
            with self._lock:
                plan["execution"]["snapshot_cleanup"] = cleanup_status
                self._persist_plan(plan)
                rolled_back = deepcopy(plan)
            self._kernel.record_event(
                "kernel.repair.rolled_back", {"plan_id": plan_id}, actor_id=approver_id,
            )
            return rolled_back
        except Exception as exc:
            with self._lock:
                plan["status"] = "rollback_failed"
                plan["execution"] = {
                    **(plan.get("execution") or {}),
                    "rollback": "failed",
                    "rollback_error_type": type(exc).__name__,
                }
                self._persist_plan(plan)
                failed = deepcopy(plan)
            self._kernel.record_event(
                "kernel.repair.rollback_failed",
                {"plan_id": plan_id, "error_type": type(exc).__name__},
                actor_id=approver_id,
            )
            return failed

    def _cleanup_snapshot(self, plan_id: str) -> str:
        """Best-effort ciphertext cleanup; cleanup failure never falsifies rollback."""
        try:
            deleted = self._kernel.store.delete_repair_snapshot(plan_id)
        except Exception:
            return "pending"
        finally:
            self._snapshots.pop(plan_id, None)
        return "deleted" if deleted else "already_absent"

    def _restore_snapshot(self, plan: dict[str, object]) -> object:
        """Restore a snapshot only through the explicitly supplied trusted codec."""
        if self._snapshot_codec is None:
            return _SNAPSHOT_RESTORE_FAILED
        plan_id = str(plan.get("plan_id", ""))
        try:
            stored = self._kernel.store.get_repair_snapshot(plan_id)
            if stored is None:
                return _SNAPSHOT_RESTORE_FAILED
            proposal_list = plan.get("proposals")
            if not isinstance(proposal_list, list) or len(proposal_list) != 1:
                return _SNAPSHOT_RESTORE_FAILED
            proposal = proposal_list[0]
            if not isinstance(proposal, dict):
                return _SNAPSHOT_RESTORE_FAILED
            context = {
                "plan_id": plan_id,
                "operation": proposal.get("operation"),
                "finding": proposal.get("finding"),
            }
            snapshot = self._snapshot_codec.open(stored["ciphertext"], context)
            self._snapshots[plan_id] = snapshot
            return snapshot
        except Exception:
            return _SNAPSHOT_RESTORE_FAILED

    def _persist_plan(self, plan: dict[str, object]) -> None:
        """Durably store plan/approval metadata, never a recovery snapshot."""
        self._kernel.store.save_repair_plan(
            str(plan["plan_id"]),
            plan,
            datetime.now(timezone.utc).isoformat(),
        )

    def _require_plan(self, plan_id: str) -> dict[str, object]:
        plan = self._plans.get(plan_id)
        if plan is None:
            raise KeyError("repair plan not found")
        return plan

    def _assert_plan_integrity(self, plan: dict[str, object]) -> None:
        """Quarantine in-memory plan tampering before approval or repair actions."""
        expected = plan.get("plan_digest")
        if isinstance(expected, str) and expected == self._digest(plan):
            return
        plan["status"] = "integrity_error"
        plan["approval"] = None
        plan["execution"] = {
            "recovery_note": (
                "Plan content no longer matches its immutable approval digest. "
                "All approval, execution and rollback actions are blocked."
            ),
        }
        self._persist_plan(plan)
        self._kernel.record_event(
            "kernel.repair.plan_integrity_rejected",
            {"plan_id": plan.get("plan_id")},
        )
        raise ValueError("repair plan integrity check failed; all actions are blocked")

    @staticmethod
    def _digest(plan: dict[str, object]) -> str:
        unsigned = {
            key: value
            for key, value in plan.items()
            if key not in {"plan_digest", "status", "approval", "execution"}
        }
        proposals = unsigned.get("proposals")
        if isinstance(proposals, list):
            unsigned["proposals"] = [
                {
                    key: value
                    for key, value in proposal.items()
                    if key not in {"executable", "reversible", "execution_note"}
                }
                if isinstance(proposal, dict)
                else proposal
                for proposal in proposals
            ]
        encoded = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), default=str)
        return sha256(encoded.encode("utf-8")).hexdigest()
