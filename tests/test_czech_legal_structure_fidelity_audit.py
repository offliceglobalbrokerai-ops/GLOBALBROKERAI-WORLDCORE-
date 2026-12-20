from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_structure_fidelity_audit import (
    CzechLegalStructureFidelityAuditError,
    CzechLegalStructureFidelityAuditor,
)
from worldcore.czech_legal_structure_importer import (
    CzechLegalStructureImportReview,
    CzechLegalStructureImporter,
)
from worldcore.czech_legal_provision_structure import CzechLegalProvisionStructureRegistry
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


def fixture_data(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "archive.sqlite")
    registry = CzechLegalProvisionStructureRegistry(archive, tmp_path / "structure.sqlite")
    importer = CzechLegalStructureImporter(archive, registry)
    envelope = {
        "schema_id": importer.SCHEMA_ID, "schema_version": importer.SCHEMA_VERSION,
        "jurisdiction_id": "CZ", "act_id": "1/2020", "version_id": "v1",
        "effective_from": "2020-01-01", "effective_until": None,
        "nodes": [
            {"node_id": "root", "parent_node_id": None, "node_type": "part",
             "label": "ČÁST I", "ordinal": 0, "text": "", "effective_from": "2020-01-01",
             "effective_until": None, "source_excerpt": "ČÁST I", "citation_fragment": None},
            {"node_id": "p1", "parent_node_id": "root", "node_type": "paragraph",
             "label": "§ 1", "ordinal": 0, "text": "Původní text", "effective_from": "2020-01-01",
             "effective_until": None, "source_excerpt": "§ 1 Původní text",
             "citation_fragment": "#par_1"},
        ],
    }
    raw = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode()
    record = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA", external_document_id="snapshot",
        source_url="https://e-sbirka.gov.cz/sb/2020/1", rights_status="permitted",
        media_type="application/json",
    ), raw)
    review = CzechLegalStructureImportReview(
        reviewed_by="reviewer", reviewed_at=datetime.now(timezone.utc).isoformat(),
        source_schema_id=importer.SCHEMA_ID, source_schema_version=importer.SCHEMA_VERSION,
        source_snapshot_id="snapshot", approved=True,
    )
    importer.import_json(raw, source_archive_id=record["archive_id"], review=review)
    auditor = CzechLegalStructureFidelityAuditor(registry)
    return envelope, raw, registry, auditor


def test_reports_exact_match(tmp_path):
    _, raw, _, auditor = fixture_data(tmp_path)
    result = auditor.audit_json(raw)
    assert result["status"] == "match"
    assert result["issue_count"] == 0
    assert result["structure_complete"] is False


def test_detects_missing_node(tmp_path):
    envelope, _, _, auditor = fixture_data(tmp_path)
    envelope["nodes"].pop()
    raw = json.dumps(envelope, ensure_ascii=False).encode()
    result = auditor.audit_json(raw)
    assert result["missing_node_ids"] == ["p1"]


def test_detects_changed_text(tmp_path):
    envelope, _, _, auditor = fixture_data(tmp_path)
    envelope["nodes"][1]["text"] = "Jiný text"
    raw = json.dumps(envelope, ensure_ascii=False).encode()
    result = auditor.audit_json(raw)
    assert any(item["node_id"] == "p1" and item["field"] == "text"
               for item in result["field_differences"])


def test_detects_changed_citation_fragment(tmp_path):
    envelope, _, _, auditor = fixture_data(tmp_path)
    envelope["nodes"][1]["citation_fragment"] = "#par_2"
    raw = json.dumps(envelope, ensure_ascii=False).encode()
    result = auditor.audit_json(raw)
    assert any(item["field"] == "citation_fragment" for item in result["field_differences"])


def test_rejects_duplicate_expected_ids(tmp_path):
    envelope, _, _, auditor = fixture_data(tmp_path)
    envelope["nodes"].append(dict(envelope["nodes"][0]))
    raw = json.dumps(envelope, ensure_ascii=False).encode()
    with pytest.raises(CzechLegalStructureFidelityAuditError):
        auditor.audit_json(raw)


def test_rejects_wrong_jurisdiction(tmp_path):
    _, raw, _, auditor = fixture_data(tmp_path)
    with pytest.raises(CzechLegalStructureFidelityAuditError):
        auditor.audit_json(raw, jurisdiction_id="SK")


def test_rejects_wrong_version(tmp_path):
    _, raw, _, auditor = fixture_data(tmp_path)
    with pytest.raises(CzechLegalStructureFidelityAuditError):
        auditor.audit_json(raw, version_id="v2")


def test_detects_registry_extra_node(tmp_path):
    envelope, raw, registry, auditor = fixture_data(tmp_path)
    from worldcore.czech_legal_provision_structure import LegalStructureNode
    # Append a valid node under the existing root with the next sibling ordinal.
    source = registry.get_node("CZ", "1/2020", "v1", "root")
    node = LegalStructureNode(
        jurisdiction_id="CZ", act_id="1/2020", version_id="v1", node_id="extra",
        parent_node_id="root", node_type="paragraph", label="§ 2", ordinal=1,
        effective_from="2020-01-01", effective_until=None,
        source_archive_id=source["source_archive_id"], source_excerpt="§ 2",
        extraction_method="test", reviewed_by="reviewer",
        reviewed_at=datetime.now(timezone.utc).isoformat(), text="Extra",
    )
    registry.add_nodes([node])
    result = auditor.audit_json(raw)
    assert result["extra_node_ids"] == ["extra"]
