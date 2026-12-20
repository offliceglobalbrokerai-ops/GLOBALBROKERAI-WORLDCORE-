import hashlib
import json

import pytest

from worldcore.legal_deadline_reconciliation import (
    DeadlineReconciliationError,
    LegalDeadlineReconciliationEngine,
)


class CalculationStub:
    def __init__(self, due="2026-12-30"):
        self.record = {
            "calculation_id": "calc-1",
            "service_effect_assessment_id": "assessment-1",
            "remedy_rule_id": "rule-1",
            "jurisdiction_id": "CZ",
            "proceeding_type": "civil",
            "remedy_type": "appeal",
            "trigger_at": "2026-12-20T10:00:00+00:00",
            "trigger_date": "2026-12-20",
            "period_value": 10,
            "period_unit": "calendar_days",
            "counting_convention": "calendar",
            "start_day_included": 0,
            "calendar_id": None,
            "base_due_date": due,
            "final_due_date": due,
            "adjustment_rule": "no_extension",
            "calculation_steps": ["step one", "step two"],
            "calculation_status": "candidate_calculated",
            "exception_instruction": None,
            "reviewed_by": "reviewer",
            "reviewed_at": "2026-12-20T10:00:00+00:00",
            "source_ref": "source",
            "source_sha256": "a" * 64,
            "source_excerpt": "excerpt",
        }
        canonical = json.dumps(self.record, sort_keys=True, ensure_ascii=False)
        self.record["calculation_sha256"] = hashlib.sha256(
            canonical.encode("utf-8")
        ).hexdigest()

    def get_calculation(self, calculation_id):
        if calculation_id != "calc-1":
            return None
        return {
            **self.record,
            "legal_applicability_verified": False,
            "deadline_legally_confirmed": False,
            "manual_legal_review_required": True,
        }


class LifecycleStub:
    def __init__(self, events=None, projection=None, hash_report=None):
        self.events = events or []
        self.projection = projection or {
            "projected_candidate_due_date": "2026-12-30",
            "suspended_flag": False,
            "completed_flag": False,
            "cancelled_flag": False,
            "findings": [],
        }
        self.hash_report = hash_report or {
            "event_hashes_verified": True,
            "findings": [],
        }

    def list_events(self, calculation_id):
        return self.events

    def project(self, calculation_id):
        return self.projection

    def verify_event_hashes(self, calculation_id):
        return self.hash_report


def make_event(event_id="event-1", kind="review_note", due=None,
               effective="2026-12-21"):
    return {
        "event_id": event_id,
        "event_type": kind,
        "effective_date": effective,
        "resulting_due_date": due,
    }


def test_clean_reconciliation_reports_no_data_conflicts():
    engine = LegalDeadlineReconciliationEngine(CalculationStub(), LifecycleStub())
    result = engine.reconcile("calc-1")
    assert result["reconciliation_status"] == "no_data_conflicts_detected"
    assert result["legal_deadline_correctness_verified"] is False


def test_unknown_calculation_is_rejected():
    engine = LegalDeadlineReconciliationEngine(CalculationStub(), LifecycleStub())
    with pytest.raises(DeadlineReconciliationError, match="Unknown"):
        engine.reconcile("missing")


def test_changed_due_date_is_reported():
    projection = {
        "projected_candidate_due_date": "2027-01-05",
        "suspended_flag": False, "completed_flag": False,
        "cancelled_flag": False, "findings": [],
    }
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(projection=projection)
    )
    result = engine.reconcile("calc-1")
    assert "DEADLINE_DATE_CHANGED" in {item["code"] for item in result["findings"]}


def test_open_suspension_is_critical():
    projection = {
        "projected_candidate_due_date": "2026-12-30",
        "suspended_flag": True, "completed_flag": False,
        "cancelled_flag": False, "findings": [],
    }
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(projection=projection)
    )
    assert engine.reconcile("calc-1")["critical_conflict_count"] == 1


def test_event_hash_failure_is_reported():
    report = {
        "event_hashes_verified": False,
        "findings": [{"event_id": "event-1", "code": "EVENT_HASH_MISMATCH"}],
    }
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(
            events=[make_event()], hash_report=report
        )
    )
    result = engine.reconcile("calc-1")
    assert "EVENT_HASH_MISMATCH" in {item["code"] for item in result["findings"]}


def test_event_before_trigger_is_reported():
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(
            events=[make_event(effective="2026-12-19")]
        )
    )
    result = engine.reconcile("calc-1")
    assert "EVENT_PRECEDES_TRIGGER" in {item["code"] for item in result["findings"]}


def test_extension_due_on_or_before_effective_date_is_reported():
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(
            events=[make_event(kind="extension", due="2026-12-21")]
        )
    )
    result = engine.reconcile("calc-1")
    assert "NON_FUTURE_RESULTING_DUE_DATE" in {
        item["code"] for item in result["findings"]
    }


def test_event_after_terminal_state_is_reported():
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(events=[
            make_event("event-1", "completion"),
            make_event("event-2", "review_note", effective="2026-12-22"),
        ])
    )
    result = engine.reconcile("calc-1")
    assert "EVENT_AFTER_TERMINAL_STATE" in {
        item["code"] for item in result["findings"]
    }


def test_calculation_hash_tampering_is_reported():
    calculations = CalculationStub()
    calculations.record["source_excerpt"] = "tampered"
    engine = LegalDeadlineReconciliationEngine(calculations, LifecycleStub())
    result = engine.reconcile("calc-1")
    assert result["calculation_hash_verified"] is False
    assert "CALCULATION_HASH_MISMATCH" in {
        item["code"] for item in result["findings"]
    }


def test_terminal_state_conflict_is_reported():
    projection = {
        "projected_candidate_due_date": "2026-12-30",
        "suspended_flag": False, "completed_flag": True,
        "cancelled_flag": True,
        "findings": ["Both completion and cancellation are recorded"],
    }
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(projection=projection)
    )
    result = engine.reconcile("calc-1")
    assert "CONFLICTING_TERMINAL_EVENTS" in {
        item["code"] for item in result["findings"]
    }


def test_interruption_requires_manual_recalculation():
    projection = {
        "projected_candidate_due_date": "2026-12-30",
        "suspended_flag": False, "completed_flag": False,
        "cancelled_flag": False,
        "findings": ["Interruption requires a separately reviewed recalculation"],
    }
    engine = LegalDeadlineReconciliationEngine(
        CalculationStub(), LifecycleStub(projection=projection)
    )
    result = engine.reconcile("calc-1")
    assert "INTERRUPTION_RECALCULATION_REQUIRED" in {
        item["code"] for item in result["findings"]
    }


def test_invalid_empty_calculation_id_is_rejected():
    engine = LegalDeadlineReconciliationEngine(CalculationStub(), LifecycleStub())
    with pytest.raises(DeadlineReconciliationError):
        engine.reconcile(" ")
