import sqlite3

from worldcore.legal_ingest import SCHEMA
from worldcore.legal_reconcile import reconcile_records


def seeded_db():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    db.execute(
        """INSERT INTO source_record
        (source_name, source_record_id, record_type, payload_json, payload_sha256,
         first_seen_at, last_seen_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("acts", "urn:act:1", "act", "{}", "hash1", "2026-01-01", "2026-01-01"),
    )
    db.commit()
    return db


def test_reconcile_reports_missing_and_unexpected_ids():
    report = reconcile_records(
        seeded_db(), "acts",
        [{"iri": "urn:act:1"}, {"iri": "urn:act:2"}],
    )
    assert report["status"] == "incomplete"
    assert report["matched_records"] == 1
    assert report["missing_records"] == ["urn:act:2"]
    assert report["unexpected_imported_records"] == []
    assert report["coverage_ratio"] == 0.5


def test_reconcile_detects_duplicate_and_malformed_inventory_rows():
    report = reconcile_records(
        seeded_db(), "acts",
        [{"iri": "urn:act:1"}, {"iri": "urn:act:1"}, {"label": "no identifier"}],
    )
    assert report["status"] == "incomplete"
    assert report["duplicate_expected_identifiers"] == ["urn:act:1"]
    assert len(report["malformed_expected_records"]) == 1


def test_reconcile_does_not_claim_success_for_empty_inventory():
    report = reconcile_records(seeded_db(), "acts", [])
    assert report["status"] == "incomplete"
    assert report["coverage_ratio"] is None
    assert report["unexpected_imported_records"] == ["urn:act:1"]
