import sqlite3
from datetime import date, datetime, timezone

import pytest

from worldcore.legal_deadline_events_and_extension import (
    DeadlineLifecycleEvent,
    DeadlineEventError,
    LegalDeadlineEventsAndExtensionEngine,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
HASH = "b" * 64


class CalculationStub:
    def get_calculation(self, calculation_id):
        if calculation_id != "calc-1":
            return None
        return {"calculation_id": "calc-1", "trigger_date": "2026-12-20",
                "final_due_date": "2026-12-30"}


def event(event_id="event-1", kind="suspension", occurred=NOW,
          effective=date(2026, 12, 20), due=None, related=None):
    return DeadlineLifecycleEvent(
        event_id, "calc-1", kind, occurred, effective,
        "Reviewed event and source", "court-order", HASH, "source excerpt",
        "reviewer", NOW, due, related, {"review_status": "reviewed"},
    )


def make_engine():
    return LegalDeadlineEventsAndExtensionEngine(CalculationStub())


def test_add_and_list_suspension_event():
    engine = make_engine()
    engine.add_event(event())
    rows = engine.list_events("calc-1")
    assert len(rows) == 1
    assert rows[0]["event_type"] == "suspension"


def test_extension_requires_resulting_due_date():
    with pytest.raises(DeadlineEventError):
        make_engine().add_event(event(kind="extension"))


def test_non_extension_cannot_set_resulting_due_date():
    with pytest.raises(DeadlineEventError):
        make_engine().add_event(event(due=date(2027, 1, 5)))


def test_resumption_requires_suspension_reference():
    with pytest.raises(DeadlineEventError):
        make_engine().add_event(event(kind="resumption", related=None))


def test_resumption_must_link_to_existing_suspension():
    engine = make_engine()
    engine.add_event(event())
    resumed = event("event-2", "resumption",
                    datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
                    date(2026, 12, 21), related="event-1")
    engine.add_event(resumed)
    assert len(engine.list_events("calc-1")) == 2


def test_resumption_cannot_link_to_another_calculation():
    engine = make_engine()
    engine.add_event(event())
    with pytest.raises(DeadlineEventError):
        engine.add_event(event(
            "event-2", "resumption",
            datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
            date(2026, 12, 21), related="missing",
        ))


def test_extension_updates_projection_only_as_candidate():
    engine = make_engine()
    extension = event(
        "event-1", "extension", NOW, date(2026, 12, 20), date(2027, 1, 5)
    )
    engine.add_event(extension)
    result = engine.project("calc-1")
    assert result["projected_candidate_due_date"] == "2027-01-05"
    assert result["projection_is_legal_determination"] is False


def test_suspension_and_resumption_projection():
    engine = make_engine()
    engine.add_event(event())
    engine.add_event(event(
        "event-2", "resumption",
        datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
        date(2026, 12, 21), related="event-1",
    ))
    result = engine.project("calc-1")
    assert result["suspended_flag"] is False
    assert result["event_count"] == 2


def test_events_must_be_appended_chronologically():
    engine = make_engine()
    engine.add_event(event())
    earlier = event(
        "event-2", "review_note",
        datetime(2026, 12, 19, 10, tzinfo=timezone.utc),
        date(2026, 12, 19),
    )
    with pytest.raises(DeadlineEventError, match="chronological"):
        engine.add_event(earlier)


def test_duplicate_event_id_conflict_rejected():
    engine = make_engine()
    engine.add_event(event())
    with pytest.raises(DeadlineEventError, match="Conflicting"):
        engine.add_event(event("event-1", "review_note"))


def test_unknown_calculation_rejected():
    engine = LegalDeadlineEventsAndExtensionEngine(CalculationStub())
    bad = DeadlineLifecycleEvent(
        "x", "missing", "review_note", NOW, date(2026, 12, 20), "reason",
        "source", HASH, "excerpt", "reviewer", NOW,
    )
    with pytest.raises(DeadlineEventError, match="Unknown"):
        engine.add_event(bad)


def test_append_only_event_table():
    engine = make_engine()
    engine.add_event(event())
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with engine._connect() as db:
            db.execute(
                "UPDATE legal_deadline_lifecycle_events SET explanation = ? "
                "WHERE event_id = ?", ("tampered", "event-1"),
            )


def test_projection_flags_conflicting_terminal_states():
    engine = make_engine()
    engine.add_event(event())
    engine.add_event(event(
        "event-2", "completion",
        datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
        date(2026, 12, 21),
    ))
    engine.add_event(event(
        "event-3", "cancellation",
        datetime(2026, 12, 22, 10, tzinfo=timezone.utc),
        date(2026, 12, 22),
    ))
    result = engine.project("calc-1")
    assert any("Both completion and cancellation" in item for item in result["findings"])



def test_suspension_cannot_be_resumed_twice():
    engine = make_engine()
    engine.add_event(event())
    engine.add_event(event(
        "event-2", "resumption",
        datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
        date(2026, 12, 21), related="event-1",
    ))
    with pytest.raises(DeadlineEventError, match="already has a resumption"):
        engine.add_event(event(
            "event-3", "resumption",
            datetime(2026, 12, 22, 10, tzinfo=timezone.utc),
            date(2026, 12, 22), related="event-1",
        ))


def test_interruption_is_flagged_for_manual_recalculation():
    engine = make_engine()
    engine.add_event(event(kind="interruption"))
    result = engine.project("calc-1")
    assert any("separately reviewed recalculation" in item
               for item in result["findings"])


def test_event_hash_verification():
    engine = make_engine()
    engine.add_event(event())
    result = engine.verify_event_hashes("calc-1")
    assert result["event_hashes_verified"] is True
    assert result["legal_effect_verified"] is False
