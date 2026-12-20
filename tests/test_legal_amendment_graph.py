from __future__ import annotations

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_amendment_graph import AmendmentEdge, LegalAmendmentGraph


def make_graph(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    doc = RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-gazette", external_document_id="2026-1",
        source_url="https://example.gov.cz/2026/1", rights_status="permitted",
    )
    evidence = archive.archive(doc, b"official evidence bytes")
    return archive, evidence, LegalAmendmentGraph(archive, ":memory:")


def edge(evidence, source="2026/10", target="1993/1", **kwargs):
    return AmendmentEdge(
        jurisdiction_id="CZ", amending_act_id=source, amended_act_id=target,
        relation_type="amends", published_on="2026-01-02", effective_from="2026-02-01",
        source_archive_id=evidence["archive_id"], **kwargs,
    )


def test_add_edge_and_preserve_evidence_hash(tmp_path):
    archive, evidence, graph = make_graph(tmp_path)
    saved = graph.add_edge(edge(evidence))
    assert saved["source_sha256"] == evidence["content_sha256"]
    assert graph.incoming("CZ", "1993/1")[0]["edge_id"] == saved["edge_id"]


def test_duplicate_is_idempotent(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    first = graph.add_edge(edge(evidence))
    second = graph.add_edge(edge(evidence))
    assert first["edge_id"] == second["edge_id"]


def test_self_reference_rejected(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    with pytest.raises(ValueError, match="cannot amend itself"):
        graph.add_edge(edge(evidence, source="X", target="X"))


def test_cycle_rejected(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    graph.add_edge(edge(evidence, source="A", target="B"))
    graph.add_edge(edge(evidence, source="B", target="C"))
    with pytest.raises(ValueError, match="cycle"):
        graph.add_edge(edge(evidence, source="C", target="A"))


def test_unsupported_relation_rejected(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    item = edge(evidence)
    item = AmendmentEdge(**{**item.__dict__, "relation_type": "invented"})
    with pytest.raises(ValueError, match="relation_type"):
        graph.add_edge(item)


def test_wrong_jurisdiction_evidence_rejected(tmp_path):
    archive, evidence, graph = make_graph(tmp_path)
    other = RawLegalDocument(
        jurisdiction_id="SK", source_id="sk-source", external_document_id="1",
        source_url="https://example.sk/1", rights_status="permitted",
    )
    sk = archive.archive(other, b"sk evidence")
    with pytest.raises(ValueError, match="jurisdiction"):
        graph.add_edge(edge(sk))


def test_unpermitted_evidence_rejected(tmp_path):
    archive, _, graph = make_graph(tmp_path)
    restricted = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-gazette", external_document_id="restricted",
        source_url="https://example.gov.cz/restricted", rights_status="restricted",
    ), b"restricted evidence")
    with pytest.raises(PermissionError, match="permitted"):
        graph.add_edge(edge(restricted))


def test_invalid_date_rejected(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    item = edge(evidence)
    item = AmendmentEdge(**{**item.__dict__, "effective_from": "01-02-2026"})
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        graph.add_edge(item)


def test_graph_status_does_not_claim_legal_verification(tmp_path):
    _, evidence, graph = make_graph(tmp_path)
    graph.add_edge(edge(evidence))
    status = graph.graph_status()
    assert status["edge_count"] == 1
    assert status["legal_relationships_verified"] is False
