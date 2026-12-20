"""Reconcile procedural deadline calculations with lifecycle event history.

This engine detects data and chronology conflicts. It does not decide the
legal effect of an event or certify that a deadline is legally correct.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


class DeadlineReconciliationError(ValueError):
    """Raised when reconciliation inputs cannot be evaluated."""


class LegalDeadlineReconciliationEngine:
    """Produces an auditable conflict report from calculation and event records."""

    def __init__(self, calculation_engine: Any, lifecycle_engine: Any) -> None:
        if calculation_engine is None or lifecycle_engine is None:
            raise DeadlineReconciliationError(
                "Calculation and lifecycle engines are required"
            )
        self.calculation_engine = calculation_engine
        self.lifecycle_engine = lifecycle_engine

    @staticmethod
    def _calculation_hash(calculation: dict[str, Any]) -> str:
        payload = {
            key: value
            for key, value in calculation.items()
            if key not in {
                "calculation_sha256",
                "legal_applicability_verified",
                "deadline_legally_confirmed",
                "manual_legal_review_required",
            }
        }
        payload["calculation_steps"] = json.dumps(
            calculation["calculation_steps"], ensure_ascii=False
        )
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def reconcile(self, calculation_id: str) -> dict[str, Any]:
        if not isinstance(calculation_id, str) or not calculation_id.strip():
            raise DeadlineReconciliationError("calculation_id is required")
        calculation = self.calculation_engine.get_calculation(calculation_id)
        if calculation is None:
            raise DeadlineReconciliationError("Unknown deadline calculation")
        events = self.lifecycle_engine.list_events(calculation_id)
        projection = self.lifecycle_engine.project(calculation_id)
        hash_report = self.lifecycle_engine.verify_event_hashes(calculation_id)
        findings: list[dict[str, str]] = []

        def add(code: str, severity: str, detail: str) -> None:
            findings.append({"code": code, "severity": severity, "detail": detail})

        expected_hash = self._calculation_hash(calculation)
        if expected_hash != calculation["calculation_sha256"]:
            add(
                "CALCULATION_HASH_MISMATCH", "critical",
                "Stored calculation content does not match its SHA-256 digest",
            )
        if events and not hash_report["event_hashes_verified"]:
            for item in hash_report["findings"]:
                add(
                    item["code"], "critical",
                    f"Event integrity failure: {item['event_id']}",
                )
        original_due = calculation["final_due_date"]
        projected_due = projection["projected_candidate_due_date"]
        if projected_due != original_due:
            add(
                "DEADLINE_DATE_CHANGED",
                "warning",
                f"Candidate due date changed from {original_due} to {projected_due}",
            )
        if projection["suspended_flag"]:
            add(
                "OPEN_SUSPENSION",
                "critical",
                "A suspension event has no recorded resumption",
            )
        if projection["completed_flag"] and projection["cancelled_flag"]:
            add(
                "CONFLICTING_TERMINAL_EVENTS",
                "critical",
                "Both completion and cancellation are recorded",
            )
        for detail in projection["findings"]:
            if "requires review" in detail or "without active suspension" in detail:
                add("LIFECYCLE_SEQUENCE_CONFLICT", "critical", detail)
            elif "Interruption" in detail:
                add("INTERRUPTION_RECALCULATION_REQUIRED", "warning", detail)
            elif "Review note" in detail:
                add("REVIEW_NOTE", "info", detail)

        terminal_seen = False
        for event in events:
            if terminal_seen:
                add(
                    "EVENT_AFTER_TERMINAL_STATE", "critical",
                    f"Event {event['event_id']} follows a completion or cancellation",
                )
            if event["event_type"] in {"completion", "cancellation"}:
                terminal_seen = True
            if event["effective_date"] < calculation["trigger_date"]:
                add(
                    "EVENT_PRECEDES_TRIGGER", "critical",
                    f"Event {event['event_id']} predates the calculation trigger",
                )
            if event["event_type"] in {"extension", "correction"}:
                due = event["resulting_due_date"]
                if due <= event["effective_date"]:
                    add(
                        "NON_FUTURE_RESULTING_DUE_DATE", "warning",
                        f"Event {event['event_id']} sets due date {due} "
                        f"on or before its effective date",
                    )

        severity_order = {"critical": 0, "warning": 1, "info": 2}
        findings.sort(key=lambda item: (
            severity_order[item["severity"]], item["code"], item["detail"]
        ))
        critical = sum(item["severity"] == "critical" for item in findings)
        warnings = sum(item["severity"] == "warning" for item in findings)
        return {
            "calculation_id": calculation_id,
            "original_candidate_due_date": original_due,
            "projected_candidate_due_date": projected_due,
            "event_count": len(events),
            "calculation_hash_verified": expected_hash == calculation["calculation_sha256"],
            "event_hashes_verified": hash_report["event_hashes_verified"],
            "critical_conflict_count": critical,
            "warning_count": warnings,
            "finding_count": len(findings),
            "findings": findings,
            "reconciliation_status": (
                "conflicts_detected" if critical or warnings else "no_data_conflicts_detected"
            ),
            "legal_deadline_correctness_verified": False,
            "legal_effect_verified": False,
            "manual_legal_review_required": True,
        }
