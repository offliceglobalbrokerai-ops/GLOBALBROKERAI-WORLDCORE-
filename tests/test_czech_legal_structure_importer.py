from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_structure_importer import (
    CzechLegalStructureImportError,
    CzechLegalStructureImportReview,
    CzechLegalStructureImporter,
)
from worldcore.czech_legal_provision_structure import CzechLegalProvisionStructureRegistry
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


@pytest.fixture
def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "archive.sqlite")
    registry = CzechLegalProvisionStructureRegistry(archive, tmp_path / "structure.sqlite")
    importer = CzechLegalStructureImporter(archive, registry)
    return archive, registry, importer


def make_source(setup, envelope):
    raw = json.dumps(envelope, ensure_ascii=False, separators=(",", ":")).encode()
    archived = setup[0].archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA",
        external_document_id="normalized-1", source_url="https://e-sbirka.gov.cz/sb/2020/1",
        rights_status="permitted", media_type="application/json",
    ), raw)
    return raw, archived["archive_id"]


def envelope():
    return {
        "schema_id": CzechLegalStructureImporter.SCHEMA_ID,
        "schema_version": "1.0.0", "jurisdiction_id": "CZ",
        "act_id": "1/2020", "version_id": "v-2020",
        "effective_from": "2020-01-01", "effective_until": None,
        "nodes": [
            {"node_id": "p1", "parent_node_id": None, "node_type": "part",
             "label": "ČÁST I", "ordinal": 0, "text": "",
             "source_excerpt": "ČÁST I"},
            {"node_id": "sec1", "parent_node_id": "p1", "node_type": "paragraph",
             "label": "§ 1", "ordinal": 0, "text": "Text paragrafu",
             "source_excerpt": "§ 1 Text paragrafu", "citation_fragment": "#par_1"},
        ],
    }


def review():
    return CzechLegalStructureImportReview(
        reviewed_by="reviewer", reviewed_at=datetime.now(timezone.utc).isoformat(),
        source_schema_id=CzechLegalStructureImporter.SCHEMA_ID,
        source_schema_version="1.0.0", source_snapshot_id="snapshot-1", approved=True,
    )


def test_imports_normalized_hierarchy(setup):
    raw, archive_id = make_source(setup, envelope())
    result = setup[2].import_json(raw, source_archive_id=archive_id, review=review())
    assert result["node_count"] == 2
    assert result["version_completeness_verified"] is False
    rows = setup[1].list_nodes("CZ", "1/2020", "v-2020")
    assert [row["node_id"] for row in rows] == ["p1", "sec1"]


def test_rejects_unapproved_review(setup):
    raw, archive_id = make_source(setup, envelope())
    bad = CzechLegalStructureImportReview(
        reviewed_by="reviewer", reviewed_at=datetime.now(timezone.utc).isoformat(),
        source_schema_id=CzechLegalStructureImporter.SCHEMA_ID,
        source_schema_version="1.0.0", source_snapshot_id="snapshot-1", approved=False,
    )
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=archive_id, review=bad)


def test_rejects_schema_version_mismatch(setup):
    data = envelope()
    data["schema_version"] = "9.0.0"
    raw, archive_id = make_source(setup, data)
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=archive_id, review=review())


def test_rejects_bytes_not_matching_archive(setup):
    raw, archive_id = make_source(setup, envelope())
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw + b" ", source_archive_id=archive_id, review=review())


def test_rejects_cycle(setup):
    data = envelope()
    data["nodes"][0]["parent_node_id"] = "sec1"
    raw, archive_id = make_source(setup, data)
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=archive_id, review=review())


def test_rejects_missing_parent(setup):
    data = envelope()
    data["nodes"][1]["parent_node_id"] = "missing"
    raw, archive_id = make_source(setup, data)
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=archive_id, review=review())


def test_rejects_duplicate_sibling_order(setup):
    data = envelope()
    data["nodes"][1]["parent_node_id"] = None
    raw, archive_id = make_source(setup, data)
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=archive_id, review=review())


def test_rejects_non_czech_source_archive(setup):
    data = envelope()
    raw = json.dumps(data, ensure_ascii=False).encode()
    foreign = setup[0].archive(RawLegalDocument(
        jurisdiction_id="SK", source_id="SK-SOURCE", external_document_id="sk",
        source_url="https://example.com/sk", rights_status="permitted",
    ), raw)
    with pytest.raises(CzechLegalStructureImportError):
        setup[2].import_json(raw, source_archive_id=foreign["archive_id"], review=review())
