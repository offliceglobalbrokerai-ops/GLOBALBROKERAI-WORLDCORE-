from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_citation_paragraph_links import (
    LegalCitationLink,
    LegalCitationNode,
    LegalCitationParagraphLinkEngine,
)


def setup(tmp_path, rights="permitted", jurisdiction="CZ"):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    source = archive.archive(
        RawLegalDocument(
            jurisdiction_id=jurisdiction,
            source_id="official",
            external_document_id="law.pdf",
            source_url="https://example.gov.cz/law.pdf",
            rights_status=rights,
        ),
        b"official legal text with cited paragraph and reference",
    )
    engine = LegalCitationParagraphLinkEngine(archive, ":memory:")
    return archive, source, engine


def reviewed_at():
    return datetime.now(timezone.utc).isoformat()


def node(source, canonical_id, **overrides):
    values = {
        "jurisdiction_id": "CZ",
        "node_type": "legal_provision",
        "canonical_id": canonical_id,
        "title": "Section 10 - legal provision",
        "source_archive_id": source["archive_id"],
        "source_excerpt": "Section 10 paragraph 2 of the cited act.",
        "reviewed_by": "reviewer-1",
        "reviewed_at": reviewed_at(),
        "act_id": "1/2026",
        "provision_id": "§10 odst. 2",
        "version_id": "version-2026-01",
        "origin_record_id": None,
        "external_reference": None,
    }
    values.update(overrides)
    return LegalCitationNode(**values)


def link(source, source_node_id, target_node_id, **overrides):
    values = {
        "jurisdiction_id": "CZ",
        "source_node_id": source_node_id,
        "target_node_id": target_node_id,
        "relation_type": "cites",
        "source_archive_id": source["archive_id"],
        "source_excerpt": "This provision expressly refers to the target paragraph.",
        "reviewed_by": "reviewer-2",
        "reviewed_at": reviewed_at(),
        "valid_from": "2026-01-01",
        "valid_until": None,
        "source_offset_start": 0,
        "source_offset_end": 35,
        "notes": None,
    }
    values.update(overrides)
    return LegalCitationLink(**values)


def test_registers_nodes_and_evidence_linked_paragraph_relation(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "act-1-sec-10"))
    right = engine.add_node(node(source, "act-2-sec-4", act_id="2/2026", provision_id="§4"))
    edge = engine.add_link(link(source, left["node_id"], right["node_id"]))
    assert edge["relation_type"] == "cites"
    assert len(engine.list_links("CZ", left["node_id"])) == 1


def test_node_creation_is_idempotent(tmp_path):
    _, source, engine = setup(tmp_path)
    first = engine.add_node(node(source, "stable-node"))
    second = engine.add_node(node(source, "stable-node"))
    assert first["node_id"] == second["node_id"]


def test_link_creation_is_idempotent(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    right = engine.add_node(node(source, "right"))
    first = engine.add_link(link(source, left["node_id"], right["node_id"]))
    second = engine.add_link(link(source, left["node_id"], right["node_id"]))
    assert first["link_id"] == second["link_id"]


def test_rejects_missing_endpoint_node(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    with pytest.raises(LookupError, match="node"):
        engine.add_link(link(source, left["node_id"], "missing-node"))


def test_rejects_cross_jurisdiction_link(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    foreign_source = engine.archive.archive(
        RawLegalDocument(
            jurisdiction_id="SK",
            source_id="official-sk",
            external_document_id="law-sk.pdf",
            source_url="https://example.gov.sk/law.pdf",
            rights_status="permitted",
        ),
        b"Slovak source bytes",
    )
    foreign = LegalCitationNode(
        jurisdiction_id="SK",
        node_type="legal_provision",
        canonical_id="sk-provision",
        title="Slovak provision",
        source_archive_id=foreign_source["archive_id"],
        source_excerpt="Source excerpt.",
        reviewed_by="reviewer",
        reviewed_at=reviewed_at(),
        act_id="1/2026",
        provision_id="§1",
    )
    with pytest.raises(ValueError):
        engine.add_node(foreign)


def test_rejects_unknown_relation_type(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    right = engine.add_node(node(source, "right"))
    with pytest.raises(ValueError, match="relation_type"):
        engine.add_link(link(source, left["node_id"], right["node_id"],
                             relation_type="invented_legal_effect"))


def test_rejects_invalid_temporal_interval(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    right = engine.add_node(node(source, "right"))
    with pytest.raises(ValueError, match="valid_until"):
        engine.add_link(link(
            source, left["node_id"], right["node_id"],
            valid_from="2026-05-01", valid_until="2026-04-01"
        ))


def test_rejects_naive_review_timestamp(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(ValueError, match="timezone-aware"):
        engine.add_node(node(source, "bad-time", reviewed_at="2026-01-01T10:00:00"))


def test_rejects_unpermitted_source(tmp_path):
    _, source, engine = setup(tmp_path, rights="restricted")
    with pytest.raises(PermissionError):
        engine.add_node(node(source, "restricted-source"))


def test_rejects_origin_record_that_does_not_exist(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(LookupError, match="origin record"):
        engine.add_node(node(
            source, "missing-origin", node_type="legal_version",
            version_id="missing-version", origin_record_id="missing-version"
        ))


def test_verifies_archive_source_bytes(tmp_path):
    _, source, engine = setup(tmp_path)
    left = engine.add_node(node(source, "left"))
    right = engine.add_node(node(source, "right"))
    engine.add_link(link(source, left["node_id"], right["node_id"]))
    result = engine.verify_sources("CZ")
    assert result["node_count"] == 2
    assert result["link_count"] == 1
    assert result["source_integrity_verified"] is True
    assert result["citation_correctness_verified"] is False


def test_empty_graph_does_not_claim_verified_integrity(tmp_path):
    _, _, engine = setup(tmp_path)
    result = engine.verify_sources("CZ")
    assert result["source_integrity_verified"] is False
    assert result["coverage_complete"] is False
