import sqlite3

from worldcore.legal_temporal import connect, register_act, add_provision
from worldcore.legal_temporal_audit import audit_temporal_intervals


def setup_db():
    db = connect()
    register_act(
        db, act_id="act:1", jurisdiction="CZ", official_identifier="1/2020 Sb.",
        title="Test", act_type="law", source_uri="https://example.test/act",
        record_status="enacted", source_payload={},
    )
    return db


def add(db, label, start, end=None):
    add_provision(
        db, provision_id="act:1#1", act_id="act:1", provision_type="paragraph",
        official_label=label, text=label, valid_from=start, valid_to=end,
        source_uri="https://example.test/act#1",
    )


def test_adjacent_half_open_intervals_pass():
    db = setup_db()
    add(db, "v1", "2020-01-01", "2022-01-01")
    add(db, "v2", "2022-01-01")
    report = audit_temporal_intervals(db)
    assert report["passed"] is True
    assert report["issue_count"] == 0


def test_gaps_are_warnings_not_errors():
    db = setup_db()
    add(db, "v1", "2020-01-01", "2021-01-01")
    add(db, "v2", "2021-03-01")
    report = audit_temporal_intervals(db)
    assert report["passed"] is True
    assert "validity_gap" in {x["code"] for x in report["warnings"]}


def test_overlaps_inserted_outside_api_are_detected():
    db = setup_db()
    add(db, "v1", "2020-01-01", "2023-01-01")
    db.execute(
        """INSERT INTO provision_version
           (version_id, provision_id, valid_from, valid_to, text, content_sha256, source_uri)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("manual-overlap", "act:1#1", "2022-01-01", None, "bad", "hash", "https://example.test"),
    )
    report = audit_temporal_intervals(db)
    assert "validity_intervals_overlap" in {x["code"] for x in report["issues"]}


def test_open_ended_interval_overlapping_later_version_is_detected():
    db = setup_db()
    add(db, "v1", "2020-01-01")
    db.execute(
        """INSERT INTO provision_version
           (version_id, provision_id, valid_from, valid_to, text, content_sha256, source_uri)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("manual-later", "act:1#1", "2024-01-01", None, "bad", "hash", "https://example.test"),
    )
    report = audit_temporal_intervals(db)
    assert "validity_intervals_overlap" in {x["code"] for x in report["issues"]}


def test_audit_does_not_claim_legal_completeness():
    report = audit_temporal_intervals(setup_db())
    assert report["temporal_legal_completeness_proven"] is False
