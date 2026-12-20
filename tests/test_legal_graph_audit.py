import json
import sqlite3

from worldcore.legal_graph_audit import audit_records, audit_database
from worldcore.legal_ingest import SCHEMA
from worldcore.legal_graph_ingest import GRAPH_SCHEMA


def test_audit_reports_missing_required_fields_as_issues():
    report = audit_records([{
        "source_iri": "urn:act:1",
        "record_family": "legal_act",
        "references": {},
    }])
    assert report["passed"] is False
    assert report["issue_count"] == 4


def test_audit_reports_unresolved_references_as_warnings_not_facts():
    report = audit_records([{
        "source_iri": "urn:fragment:1",
        "record_family": "version_fragment",
        "fragment_id": 1,
        "references": {"parent": [{"iri": "urn:not-imported-yet"}]},
    }])
    assert report["passed"] is True
    assert report["warning_count"] == 1
    assert report["warnings"][0]["code"] == "unresolved_reference"


def test_audit_resolves_references_present_in_same_imported_graph():
    report = audit_records([
        {"source_iri": "urn:version:1", "record_family": "act_version",
         "act_iri": "urn:act:1", "version_id": 1,
         "references": {"version_fragments": [{"iri": "urn:fragment:1"}]}},
        {"source_iri": "urn:fragment:1", "record_family": "version_fragment",
         "fragment_id": 1, "references": {}},
    ])
    assert report["warning_count"] == 0
    assert report["passed"] is True


def test_audit_database_reads_normalized_records():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    db.executescript(GRAPH_SCHEMA)
    payload = {
        "source_iri": "urn:fragment:1",
        "record_family": "version_fragment",
        "fragment_id": 1,
        "references": {},
    }
    db.execute(
        """INSERT INTO normalized_legal_record
        (source_name, source_record_id, record_family, source_type,
         source_payload_sha256, mapped_payload_json, unmapped_fields_json, mapping_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        ("fragments", "urn:fragment:1", "version_fragment", "právní-akt-znění-fragment",
         "hash", json.dumps(payload), "[]", "test"),
    )
    report = audit_database(db)
    assert report["records_audited"] == 1
    assert report["passed"] is True
    db.close()
