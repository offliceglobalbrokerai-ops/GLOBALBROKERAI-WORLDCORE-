import json
import sqlite3

from worldcore.legal_document_asset_audit import audit_document_assets, audit_database
from worldcore.legal_ingest import SCHEMA
from worldcore.legal_graph_ingest import GRAPH_SCHEMA


def test_related_document_requires_stable_document_id():
    report = audit_document_assets([{
        "source_iri": "urn:doc:1", "record_family": "related_document",
        "document_id": None, "document_content_id": 42, "document_title": "Příloha",
        "references": {},
    }])
    assert report["passed"] is False
    assert report["issues"][0]["code"] == "related_document_id_missing"


def test_missing_content_and_title_are_warnings():
    report = audit_document_assets([{
        "source_iri": "urn:doc:2", "record_family": "related_document",
        "document_id": 2, "references": {},
    }])
    codes = {item["code"] for item in report["warnings"]}
    assert "document_content_id_missing" in codes
    assert "document_title_missing" in codes


def test_binary_file_reference_not_in_current_import_is_warning():
    report = audit_document_assets([{
        "source_iri": "urn:text:1", "record_family": "text_fragment",
        "fragment_id": 1, "text": "Text přílohy",
        "references": {"binary_files": [{"iri": "urn:binary:missing"}]},
    }])
    assert report["passed"] is True
    assert report["warnings"][0]["code"] == "binary_file_reference_unresolved"


def test_binary_file_reference_resolves_when_target_is_imported():
    report = audit_document_assets([
        {"source_iri": "urn:text:1", "record_family": "text_fragment",
         "references": {"binary_files": [{"iri": "urn:binary:1"}]}},
        {"source_iri": "urn:binary:1", "record_family": "unmapped",
         "references": {}},
    ])
    assert report["warning_count"] == 0
    assert report["binary_file_references"] == 1


def test_version_document_id_missing_is_warning_not_inferred():
    report = audit_document_assets([{
        "source_iri": "urn:version:1", "record_family": "act_version",
        "document_id": None, "references": {},
    }])
    assert report["passed"] is True
    assert report["warnings"][0]["code"] == "document_id_missing"


def test_audit_database_reads_normalized_payloads():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    db.executescript(GRAPH_SCHEMA)
    payload = {
        "source_iri": "urn:doc:1", "record_family": "related_document",
        "document_id": 7, "document_content_id": 70, "document_title": "Příloha",
        "references": {},
    }
    db.execute(
        """INSERT INTO normalized_legal_record
        (source_name, source_record_id, record_family, source_type,
         source_payload_sha256, mapped_payload_json, unmapped_fields_json, mapping_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        ("documents", "urn:doc:1", "related_document", "právní-akt-související-dokument",
         "hash", json.dumps(payload), "[]", "test"),
    )
    report = audit_database(db)
    assert report["related_documents"] == 1
    assert report["passed"] is True
    db.close()


def test_audit_never_claims_binary_content_or_completeness():
    report = audit_document_assets([])
    assert report["binary_content_downloaded_or_verified"] is False
    assert report["legal_document_completeness_proven"] is False
