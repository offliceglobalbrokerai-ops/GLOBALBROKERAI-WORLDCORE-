from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_provision_structure import (
    CzechLegalProvisionStructureRegistry,
    LegalProvisionStructureError,
    LegalStructureNode,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


@pytest.fixture
def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "archive.sqlite")
    registry = CzechLegalProvisionStructureRegistry(archive, tmp_path / "structure.sqlite")
    doc = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA",
        external_document_id="1-2020-structure",
        source_url="https://e-sbirka.gov.cz/sb/2020/1",
        rights_status="permitted", media_type="application/pdf",
    ), b"official promulgated source bytes")
    return archive, registry, doc["archive_id"]


def node(archive_id, node_id, node_type="part", parent=None, ordinal=0,
         start="2020-01-01", end=None, text=""):
    return LegalStructureNode(
        jurisdiction_id="CZ", act_id="1/2020", version_id="v1",
        node_id=node_id, node_type=node_type, label=node_id, ordinal=ordinal,
        parent_node_id=parent, effective_from=start, effective_until=end,
        source_archive_id=archive_id, source_excerpt="Source excerpt",
        extraction_method="human-reviewed-structure", reviewed_by="reviewer",
        reviewed_at=datetime.now(timezone.utc).isoformat(), text=text,
        citation_fragment="#par_1" if node_type == "paragraph" else None,
    )


def test_add_hierarchical_nodes_atomically(setup):
    _, registry, archive_id = setup
    result = registry.add_nodes([
        node(archive_id, "part-1", "part"),
        node(archive_id, "chapter-1", "chapter", "part-1"),
        node(archive_id, "paragraph-1", "paragraph", "chapter-1",
             text="Text paragrafu"),
    ])
    assert result["inserted_count"] == 3
    rows = registry.list_nodes("CZ", "1/2020", "v1")
    assert len(rows) == 3
    assert rows[-1]["text"] == "Text paragrafu"
    assert rows[-1]["text_sha256"]


def test_missing_parent_rejected(setup):
    _, registry, archive_id = setup
    with pytest.raises(LegalProvisionStructureError):
        registry.add_nodes([node(archive_id, "child", "paragraph", "missing")])


def test_child_interval_must_fit_parent(setup):
    _, registry, archive_id = setup
    with pytest.raises(LegalProvisionStructureError):
        registry.add_nodes([
            node(archive_id, "parent", "part", end="2021-01-01"),
            node(archive_id, "child", "paragraph", "parent",
                 start="2020-06-01", end="2022-01-01"),
        ])


def test_duplicate_sibling_ordinal_rejected(setup):
    _, registry, archive_id = setup
    with pytest.raises(LegalProvisionStructureError):
        registry.add_nodes([
            node(archive_id, "part-a", "part", ordinal=1),
            node(archive_id, "part-b", "part", ordinal=1),
        ])


def test_invalid_node_type_rejected(setup):
    _, registry, archive_id = setup
    with pytest.raises(LegalProvisionStructureError):
        registry.add_nodes([node(archive_id, "bad", "unknown")])


def test_wrong_jurisdiction_archive_rejected(setup, tmp_path):
    archive, registry, _ = setup
    other = archive.archive(RawLegalDocument(
        jurisdiction_id="SK", source_id="OTHER", external_document_id="sk-1",
        source_url="https://example.com/sk", rights_status="permitted",
    ), b"foreign source")
    with pytest.raises(LegalProvisionStructureError):
        registry.add_nodes([node(other["archive_id"], "foreign")])


def test_node_lookup_and_status(setup):
    _, registry, archive_id = setup
    registry.add_nodes([node(archive_id, "annex-1", "annex")])
    assert registry.get_node("CZ", "1/2020", "v1", "annex-1")["node_type"] == "annex"
    status = registry.structure_status()
    assert status["node_count"] == 1
    assert status["structure_complete"] is False
