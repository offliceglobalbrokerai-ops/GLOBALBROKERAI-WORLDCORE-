"""Ten-stage, one-hundred-control autonomous research workflow gate.

This is a deterministic evidence workflow, not an autonomous agent. It validates
operator-supplied stage evidence and records a hash-linked audit trail. It does
not execute experiments, authenticate reviewers, or establish truth.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping


class ResearchLoopError(ValueError):
    """Invalid stage evidence or research workflow transition."""


STAGES = (
    "question", "hypothesis", "provenance", "review", "plan",
    "test_cases", "candidates", "execution", "evaluation", "publication",
)

# Ten independently attestable controls for each of ten lifecycle stages.
_CONTROL_NAMES = (
    "scope_defined", "owner_identified", "inputs_recorded", "constraints_recorded",
    "risk_assessed", "evidence_linked", "reviewable", "bounded", "versioned",
    "decision_recorded",
)
STAGE_CONTROLS = {
    stage: tuple(f"{stage}.{name}" for name in _CONTROL_NAMES)
    for stage in STAGES
}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ResearchLoopError("evidence must be finite JSON-compatible data") from exc


class AutonomousResearchLoop:
    """Fail-closed sequential gate covering 10 stages and 100 controls."""

    def __init__(self, *, workflow_id: str, max_evidence_refs: int = 32) -> None:
        if not isinstance(workflow_id, str) or not _ID.fullmatch(workflow_id):
            raise ResearchLoopError("workflow_id must be canonical")
        if isinstance(max_evidence_refs, bool) or not isinstance(max_evidence_refs, int) or max_evidence_refs <= 0:
            raise ResearchLoopError("max_evidence_refs must be a positive integer")
        self.workflow_id = workflow_id
        self.max_evidence_refs = max_evidence_refs
        self._records: list[dict[str, Any]] = []

    @property
    def next_stage(self) -> str | None:
        return STAGES[len(self._records)] if len(self._records) < len(STAGES) else None

    @property
    def complete(self) -> bool:
        return len(self._records) == len(STAGES)

    def record_stage(self, stage: str, *, checks: Mapping[str, bool],
                     evidence_refs: tuple[str, ...] | list[str],
                     decision: str, details: Mapping[str, Any] | None = None) -> dict[str, Any]:
        expected = self.next_stage
        if expected is None:
            raise ResearchLoopError("workflow is already complete")
        if stage != expected:
            raise ResearchLoopError(f"stage order violation: expected {expected}")
        required = set(STAGE_CONTROLS[stage])
        if not isinstance(checks, Mapping) or set(checks) != required:
            missing = sorted(required - set(checks)) if isinstance(checks, Mapping) else sorted(required)
            extra = sorted(set(checks) - required) if isinstance(checks, Mapping) else []
            raise ResearchLoopError(f"control set mismatch; missing={missing}; extra={extra}")
        if any(value is not True for value in checks.values()):
            raise ResearchLoopError("all ten stage controls must be explicitly true")
        if not isinstance(evidence_refs, (tuple, list)) or not evidence_refs:
            raise ResearchLoopError("at least one evidence reference is required")
        if len(evidence_refs) > self.max_evidence_refs or any(
            not isinstance(ref, str) or not ref.strip() for ref in evidence_refs
        ):
            raise ResearchLoopError("evidence references are invalid or exceed configured bound")
        if not isinstance(decision, str) or not decision.strip():
            raise ResearchLoopError("decision record is required")
        safe_details = {} if details is None else dict(details)
        payload = {
            "workflow_id": self.workflow_id,
            "stage": stage,
            "checks": dict(sorted(checks.items())),
            "evidence_refs": list(evidence_refs),
            "decision": decision,
            "details": safe_details,
        }
        _canonical(payload)
        previous = self._records[-1]["event_sha256"] if self._records else "0" * 64
        event = {
            "sequence": len(self._records) + 1,
            "payload": payload,
            "previous_sha256": previous,
        }
        event["event_sha256"] = hashlib.sha256(_canonical(event).encode("utf-8")).hexdigest()
        self._records.append(event)
        return dict(event)

    def snapshot(self) -> dict[str, Any]:
        records = [dict(record) for record in self._records]
        body = {
            "schema_version": 1,
            "workflow_id": self.workflow_id,
            "stage_count": len(records),
            "control_count": sum(len(record["payload"]["checks"]) for record in records),
            "next_stage": self.next_stage,
            "complete": self.complete,
            "records": records,
            "chain_sha256": records[-1]["event_sha256"] if records else "0" * 64,
            "limitations": [
                "controls are explicit workflow assertions, not independently verified facts",
                "evidence references are not fetched or authenticated by this gate",
                "reviewer identity and approval authority must be enforced externally",
                "the gate does not execute candidates or experiments",
                "the hash chain is not a digital signature or trusted timestamp",
            ],
        }
        body["snapshot_sha256"] = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        return body
