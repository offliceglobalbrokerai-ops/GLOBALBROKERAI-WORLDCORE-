"""Approval-gated, allow-listed repair planning and reversible execution.

No shell commands, dynamic imports, arbitrary file edits, or inferred repair
handlers are permitted. An operator must register each operation explicitly.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any, Callable, Mapping


_RISK_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


class RepairError(RuntimeError):
    """Base error for repair planning and execution."""


class RepairApprovalError(RepairError):
    """Raised when an exact plan has not been explicitly approved."""


class RepairOperationError(RepairError):
    """Raised when an operation is unavailable or fails validation."""


@dataclass(frozen=True)
class RepairProposal:
    finding_id: str
    operation: str
    description: str
    risk: str
    reversible: bool
    parameters: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RepairPlanItem:
    finding_id: str
    operation: str
    description: str
    risk: str
    reversible: bool
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class RepairPlan:
    plan_id: str
    created_at: str
    items: tuple[RepairPlanItem, ...]
    requires_explicit_approval: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "created_at": self.created_at,
            "requires_explicit_approval": self.requires_explicit_approval,
            "items": [asdict(item) for item in self.items],
        }


@dataclass(frozen=True)
class RepairOperation:
    name: str
    risk: str
    reversible: bool
    apply: Callable[[Mapping[str, Any]], Any]
    rollback: Callable[[Any], None] | None
    verify: Callable[[Any], bool]


@dataclass
class _Execution:
    plan: RepairPlan
    approval_token: str
    requested_by: str | None = None
    approved_by: str | None = None
    completed: list[tuple[RepairOperation, Any]] = field(default_factory=list)
    status: str = "planned"


class RepairPlanner:
    """Build deterministic, allow-listed plans without executing changes."""

    def __init__(self, operations: Mapping[str, RepairOperation] | None = None) -> None:
        self._operations = dict(operations or {})

    def register_operation(self, operation: RepairOperation) -> None:
        if not operation.name or operation.name in self._operations:
            raise ValueError("repair operation name must be unique and non-empty")
        if operation.risk not in _RISK_ORDER:
            raise ValueError("unsupported repair risk")
        if operation.reversible and operation.rollback is None:
            raise ValueError("reversible operations must provide rollback")
        self._operations[operation.name] = operation

    def list_operations(self) -> list[dict[str, Any]]:
        """Return safe metadata for the explicitly registered repair handlers."""
        return [
            {
                "name": item.name,
                "risk": item.risk,
                "reversible": item.reversible,
                "has_rollback": item.rollback is not None,
            }
            for item in sorted(self._operations.values(), key=lambda value: value.name)
        ]

    def build_plan(
        self,
        findings: list[Mapping[str, Any]],
        proposals: list[RepairProposal],
    ) -> RepairPlan:
        known = {str(item.get("finding_id")) for item in findings}
        items: list[RepairPlanItem] = []
        seen: set[tuple[str, str]] = set()
        for proposal in proposals:
            operation = self._operations.get(proposal.operation)
            if operation is None:
                raise RepairOperationError(f"operation is not allow-listed: {proposal.operation}")
            if proposal.finding_id not in known:
                raise RepairOperationError("proposal references an unknown finding")
            if proposal.risk != operation.risk or proposal.reversible != operation.reversible:
                raise RepairOperationError(
                    "proposal risk/reversibility does not match registered operation"
                )
            key = (proposal.finding_id, proposal.operation)
            if key in seen:
                raise RepairOperationError("duplicate repair proposal")
            seen.add(key)
            # Round-trip through JSON to reject non-serializable or non-JSON values.
            try:
                parameters = json.loads(json.dumps(dict(proposal.parameters), allow_nan=False))
            except (TypeError, ValueError) as exc:
                raise RepairOperationError("repair parameters must be finite JSON data") from exc
            items.append(RepairPlanItem(
                finding_id=proposal.finding_id,
                operation=proposal.operation,
                description=proposal.description,
                risk=operation.risk,
                reversible=operation.reversible,
                parameters=parameters,
            ))
        items.sort(key=lambda item: (
            _RISK_ORDER[item.risk], item.finding_id, item.operation,
        ))
        canonical = json.dumps(
            [asdict(item) for item in items], sort_keys=True,
            separators=(",", ":"), default=str,
        )
        plan_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
        return RepairPlan(
            plan_id=plan_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            items=tuple(items),
        )


class RepairExecutor:
    """Execute only after explicit approval; retain rollback handles in memory."""

    def __init__(
        self,
        operations: Mapping[str, RepairOperation],
        audit: Callable[[str, Mapping[str, Any]], None] | None = None,
    ) -> None:
        self._operations = dict(operations)
        self._audit = audit or (lambda _event, _payload: None)
        self._runs: dict[str, _Execution] = {}

    def register_operation(self, operation: RepairOperation) -> None:
        if not operation.name or operation.name in self._operations:
            raise ValueError("repair operation name must be unique and non-empty")
        if operation.risk not in _RISK_ORDER:
            raise ValueError("unsupported repair risk")
        if operation.reversible and operation.rollback is None:
            raise ValueError("reversible operations must provide rollback")
        self._operations[operation.name] = operation

    def stage(self, plan: RepairPlan, *, requested_by: str | None = None) -> str:
        if plan.plan_id in self._runs:
            raise RepairError("plan has already been staged")
        if requested_by is not None and not requested_by.strip():
            raise ValueError("requested_by must be a non-empty operator identity")
        token = secrets.token_urlsafe(24)
        self._runs[plan.plan_id] = _Execution(
            plan=plan, approval_token=token, requested_by=requested_by
        )
        self._audit(
            "kernel.repair.plan_staged",
            {
                "plan_id": plan.plan_id,
                "items": len(plan.items),
                "requested_by": requested_by,
            },
        )
        return token

    def approve(self, plan_id: str, token: str, *, approved_by: str) -> None:
        run = self._runs.get(plan_id)
        if run is None or not secrets.compare_digest(run.approval_token, token):
            raise RepairApprovalError("unknown plan or invalid approval token")
        if not isinstance(approved_by, str) or not approved_by.strip():
            raise RepairApprovalError("approved_by must identify the approving operator")
        if run.status != "planned":
            raise RepairApprovalError("plan is not awaiting approval")
        # Persist the approval audit record before making the in-memory approval
        # effective. If auditing fails, execution remains blocked.
        self._audit("kernel.repair.approved", {"plan_id": plan_id, "approved_by": approved_by})
        run.approved_by = approved_by
        run.status = "approved"

    def execute(self, plan_id: str) -> dict[str, Any]:
        run = self._runs.get(plan_id)
        if run is None or run.status != "approved" or not run.approved_by:
            raise RepairApprovalError("explicit approval is required before execution")
        run.status = "running"
        try:
            for item in run.plan.items:
                operation = self._operations.get(item.operation)
                if operation is None:
                    raise RepairOperationError(
                        f"operation is no longer registered: {item.operation}"
                    )
                if operation.risk != item.risk or operation.reversible != item.reversible:
                    raise RepairOperationError("registered operation changed after planning")
                result = operation.apply(item.parameters)
                if not operation.verify(result):
                    if operation.reversible and operation.rollback is not None:
                        operation.rollback(result)
                    raise RepairOperationError(f"postcondition failed: {item.operation}")
                run.completed.append((operation, result))
                self._audit("kernel.repair.operation_succeeded", {
                    "plan_id": plan_id, "operation": item.operation,
                    "finding_id": item.finding_id,
                    "approved_by": run.approved_by,
                })
            run.status = "succeeded"
        except Exception as exc:
            # Preserve evidence of irreversible work: it cannot be rolled back by
            # this framework and must never be reported as fully reverted.
            try:
                rolled_back, retained = self._rollback_completed(run)
            except Exception as rollback_exc:
                run.status = "rollback_failed"
                try:
                    self._audit("kernel.repair.rollback_failed", {
                        "plan_id": plan_id,
                        "error_type": type(exc).__name__,
                        "rollback_error_type": type(rollback_exc).__name__,
                        "approved_by": run.approved_by,
                    })
                except Exception as audit_exc:
                    raise RepairError(
                        "repair and rollback failed; failure could not be audited"
                    ) from audit_exc
                raise RepairOperationError(
                    "repair failed and at least one rollback handler also failed"
                ) from rollback_exc
            run.status = "failed" if retained == 0 else "failed_partial"
            try:
                self._audit("kernel.repair.execution_failed", {
                    "plan_id": plan_id, "error_type": type(exc).__name__,
                    "rolled_back": rolled_back, "not_rolled_back": retained,
                    "approved_by": run.approved_by,
                })
            except Exception as audit_exc:
                raise RepairError("repair failed and failure could not be audited") from audit_exc
            raise
        return {"plan_id": plan_id, "status": run.status, "completed": len(run.completed)}

    def rollback(self, plan_id: str) -> dict[str, Any]:
        run = self._runs.get(plan_id)
        if run is None or run.status not in {
            "succeeded", "failed", "failed_partial", "rollback_failed"
        }:
            raise RepairError("only a completed or failed plan can be rolled back")
        rolled_back, retained = self._rollback_completed(run)
        run.status = "rolled_back" if retained == 0 else "partially_rolled_back"
        self._audit("kernel.repair.rollback_completed", {
            "plan_id": plan_id, "rolled_back": rolled_back,
            "not_rolled_back": retained,
            "approved_by": run.approved_by,
        })
        return {
            "plan_id": plan_id, "status": run.status,
            "rolled_back": rolled_back, "not_rolled_back": retained,
        }

    def _rollback_completed(self, run: _Execution) -> tuple[int, int]:
        rolled_back = 0
        # Remove each item from the in-memory journal only after its rollback
        # handler succeeds. If rollback itself fails, remaining entries still
        # accurately identify work that may need operator attention.
        for index in range(len(run.completed) - 1, -1, -1):
            operation, result = run.completed[index]
            if not operation.reversible or operation.rollback is None:
                continue
            operation.rollback(result)
            run.completed.pop(index)
            rolled_back += 1
        # Irreversible operations remain recorded and are never described as reverted.
        return rolled_back, len(run.completed)
