import hashlib
import json

import pytest

from worldcore.justice_quarantine import (
    JusticeQuarantineError,
    append_quarantine_event,
    build_quarantine_record,
    classify_duplicate,
    transition_quarantine_record,
)


BODY_A = hashlib.sha256(b"document-a").hexdigest()
BODY_B = hashlib.sha256(b"document-b").hexdigest()
SOURCE_A = hashlib.sha256(b"source-row-a").hexdigest()
SOURCE_B = hashlib.sha256(b"source-row-b").hexdigest()


def make_record(**changes):
    values = {
        "source_body_sha256": BODY_A,
        "source_record_fingerprint_sha256": SOURCE_A,
        "extractor_id": "parser",
        "extractor_version": "1.0",
        "reasons": ["missing_evidence"],
        "evidence_refs": ["archive://sha256/" + BODY_A],
        "observed_at_utc": "2026-12-20T12:00:00Z",
    }
    values.update(changes)
    return build_quarantine_record(**values)


def test_same_input_produces_same_record_id():
    assert make_record() == make_record()


def test_changed_evidence_changes_record_id():
    assert make_record(evidence_refs=["archive://different"])["quarantine_record_id"] != (
        make_record()["quarantine_record_id"]
    )


def test_body_and_source_duplicates_are_reported_separately():
    existing = [make_record()]
    candidate = {
        "source_body_sha256": BODY_B,
        "source_record_fingerprint_sha256": SOURCE_A,
    }
    result = classify_duplicate(candidate, existing)
    assert result["duplicate_body"] is False
    assert result["duplicate_source_record"] is True


def test_same_body_different_source_is_a_body_duplicate_only():
    candidate = {
        "source_body_sha256": BODY_A,
        "source_record_fingerprint_sha256": SOURCE_B,
    }
    result = classify_duplicate(candidate, [make_record()])
    assert result["duplicate_body"] is True
    assert result["duplicate_source_record"] is False


def test_different_document_same_case_number_is_not_duplicate():
    first = make_record(details={"case_file_number": "14 C 263/2020"})
    second = make_record(
        source_body_sha256=BODY_B,
        source_record_fingerprint_sha256=SOURCE_B,
        details={"case_file_number": "14 C 263/2020"},
    )
    result = classify_duplicate(second, [first])
    assert result["duplicate_body"] is False
    assert result["duplicate_source_record"] is False
    assert result["same_case_number_is_not_a_duplicate_rule"] is True


@pytest.mark.parametrize("kwargs", [
    {"source_body_sha256": "bad"},
    {"source_record_fingerprint_sha256": "A" * 64},
    {"source_body_sha256": None, "source_record_fingerprint_sha256": None},
    {"reasons": []},
    {"reasons": ["unknown_reason"]},
    {"details": {"not_json": object()}},
])
def test_malformed_evidence_is_rejected(kwargs):
    with pytest.raises(JusticeQuarantineError):
        make_record(**kwargs)


def test_retry_limit_is_bounded_and_retry_is_explicit():
    record = make_record()
    first = transition_quarantine_record(
        record, event_type="retry_scheduled", occurred_at_utc="t1",
        retry_limit=1, retry_delay_seconds=60,
    )
    assert first["retry"]["attempts"] == 1
    assert first["retry"]["state"] == "scheduled"
    updated = dict(record)
    updated["retry"] = first["retry"]
    updated["status"] = "retry_scheduled"
    with pytest.raises(JusticeQuarantineError, match="retry limit"):
        transition_quarantine_record(
            updated, event_type="retry_scheduled", occurred_at_utc="t2",
            retry_limit=1, retry_delay_seconds=60,
        )


def test_retry_completion_requires_scheduled_retry():
    with pytest.raises(JusticeQuarantineError, match="scheduled"):
        transition_quarantine_record(
            make_record(), event_type="retry_completed", occurred_at_utc="t1"
        )


def test_ledger_is_append_only_and_duplicate_event_is_idempotent(tmp_path):
    record = make_record()
    event = transition_quarantine_record(
        record, event_type="quarantined", occurred_at_utc="2026-12-20T12:01:00Z"
    )
    path = tmp_path / "audit" / "events.jsonl"
    assert append_quarantine_event(path, event) is True
    before = path.read_bytes()
    assert append_quarantine_event(path, event) is False
    assert path.read_bytes() == before
    assert len(path.read_text().splitlines()) == 1


def test_event_id_conflict_and_ledger_tampering_are_rejected(tmp_path):
    record = make_record()
    event = transition_quarantine_record(
        record, event_type="quarantined", occurred_at_utc="t1"
    )
    path = tmp_path / "events.jsonl"
    append_quarantine_event(path, event)
    altered = dict(event, occurred_at_utc="tampered")
    with pytest.raises(JusticeQuarantineError, match="event ID"):
        append_quarantine_event(path, altered)
    path.write_text(path.read_text() + "{broken\n")
    with pytest.raises(JusticeQuarantineError, match="malformed"):
        append_quarantine_event(path, event)


def test_release_for_review_does_not_promote_record():
    record = make_record()
    event = transition_quarantine_record(
        record, event_type="released_for_review", occurred_at_utc="t1"
    )
    assert event["event_type"] == "released_for_review"
    assert event["canonical_record_promotion_allowed"] is False
    assert event["legal_reuse_approved"] is False


def test_no_promoted_transition_is_supported():
    with pytest.raises(JusticeQuarantineError, match="unsupported"):
        transition_quarantine_record(
            make_record(), event_type="promoted", occurred_at_utc="t1"
        )


def test_event_timestamp_is_part_of_deterministic_event_identity():
    record = make_record()
    first = transition_quarantine_record(
        record, event_type="quarantined", occurred_at_utc="t1"
    )
    second = transition_quarantine_record(
        record, event_type="quarantined", occurred_at_utc="t2"
    )
    assert first["event_id"] != second["event_id"]
    assert json.loads(json.dumps(first)) == first


def test_forged_event_id_is_rejected_before_append(tmp_path):
    event = transition_quarantine_record(
        make_record(), event_type="quarantined", occurred_at_utc="t1"
    )
    forged = dict(event, event_id="0" * 64)
    with pytest.raises(JusticeQuarantineError, match="event ID"):
        append_quarantine_event(tmp_path / "events.jsonl", forged)
