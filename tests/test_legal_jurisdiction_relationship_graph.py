from datetime import datetime, timezone

import pytest

from worldcore.legal_jurisdiction_relationship_graph import (
    LegalJurisdictionGraphError,
    LegalJurisdictionRelationshipGraph,
)


REVIEWED = datetime.now(timezone.utc).isoformat()


def add_node(graph, code, *, jurisdiction="CZ", start=None, end=None):
    return graph.add_node(
        jurisdiction_id=jurisdiction,
        entity_type="legal_act",
        canonical_id=code,
        title=f"Legal act {code}",
        source_ref=f"fixture://{jurisdiction}/{code}",
        source_excerpt=f"Evidence for {code}",
        reviewed_by="test-reviewer",
        reviewed_at=REVIEWED,
        valid_from=start,
        valid_until=end,
    )


def add_edge(graph, source, target, **kwargs):
    return graph.add_edge(
        source_jurisdiction_id=kwargs.pop("source_jurisdiction_id", "CZ"),
        source_canonical_id=source,
        target_jurisdiction_id=kwargs.pop("target_jurisdiction_id", "CZ"),
        target_canonical_id=target,
        relation_type=kwargs.pop("relation_type", "amends"),
        source_ref=kwargs.pop("source_ref", f"fixture://edge/{source}/{target}"),
        source_excerpt=kwargs.pop("source_excerpt", "Relationship evidence"),
        reviewed_by="test-reviewer",
        reviewed_at=REVIEWED,
        **kwargs,
    )


def test_register_nodes_and_relationship_and_audit(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "ACT-A")
    add_node(graph, "ACT-B")
    add_edge(graph, "ACT-A", "ACT-B")
    report = graph.audit(jurisdiction_id="CZ")
    assert report["node_count"] == 2
    assert report["edge_count"] == 1
    assert report["finding_count"] == 0
    assert report["legal_relationships_verified"] is False


def test_unresolved_target_is_reported(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "ACT-A")
    add_edge(graph, "ACT-A", "MISSING")
    report = graph.audit()
    assert "UNRESOLVED_TARGET_NODE" in {
        item["code"] for item in report["findings"]
    }


def test_cross_jurisdiction_requires_explicit_permission(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "CZ-A", jurisdiction="CZ")
    with pytest.raises(LegalJurisdictionGraphError):
        add_edge(graph, "CZ-A", "EU-1", target_jurisdiction_id="EU")
    add_edge(
        graph, "CZ-A", "EU-1", target_jurisdiction_id="EU",
        relation_type="transposes", allow_cross_jurisdiction=True,
    )
    assert "CROSS_JURISDICTION_EDGE" in {
        item["code"] for item in graph.audit()["findings"]
    }


def test_cycle_sensitive_relationships_reject_cycles(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    for item in ("A", "B", "C"):
        add_node(graph, item)
    add_edge(graph, "A", "B")
    add_edge(graph, "B", "C")
    with pytest.raises(LegalJurisdictionGraphError, match="GRAPH_CYCLE_DETECTED"):
        add_edge(graph, "C", "A")


def test_temporal_edge_outside_node_scope_is_reported(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "A", start="2020-01-01", end="2022-01-01")
    add_node(graph, "B", start="2020-01-01", end="2025-01-01")
    add_edge(graph, "A", "B", valid_from="2022-01-01")
    assert "SOURCE_OUTSIDE_TEMPORAL_SCOPE" in {
        item["code"] for item in graph.audit()["findings"]
    }


def test_node_duplicate_is_idempotent_but_conflict_is_rejected(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    first = add_node(graph, "A")
    second = add_node(graph, "A")
    assert first["node_id"] == second["node_id"]
    with pytest.raises(LegalJurisdictionGraphError, match="GRAPH_NODE_ID_CONFLICT"):
        graph.add_node(
            jurisdiction_id="CZ", entity_type="legal_act", canonical_id="A",
            title="Different title", source_ref="fixture://CZ/A",
            source_excerpt="Evidence for A", reviewed_by="test-reviewer",
            reviewed_at=REVIEWED,
        )


def test_edge_duplicate_is_idempotent_and_evidence_conflict_rejected(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "A")
    add_node(graph, "B")
    first = add_edge(graph, "A", "B")
    second = add_edge(graph, "A", "B")
    assert first["edge_id"] == second["edge_id"]
    with pytest.raises(LegalJurisdictionGraphError, match="GRAPH_EDGE_EVIDENCE_CONFLICT"):
        add_edge(graph, "A", "B", source_excerpt="Different evidence")


def test_invalid_date_interval_is_rejected(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    with pytest.raises(LegalJurisdictionGraphError):
        add_node(graph, "A", start="2025-01-01", end="2024-01-01")


def test_invalid_review_timestamp_is_rejected(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    with pytest.raises(LegalJurisdictionGraphError):
        graph.add_node(
            jurisdiction_id="CZ", entity_type="legal_act", canonical_id="A",
            title="A", source_ref="fixture://A", source_excerpt="Evidence",
            reviewed_by="reviewer", reviewed_at="2026-01-01T10:00:00",
        )


def test_status_is_explicit_about_incomplete_legal_coverage(tmp_path):
    graph = LegalJurisdictionRelationshipGraph(tmp_path / "graph.db")
    add_node(graph, "A")
    status = graph.status()
    assert status["node_count"] == 1
    assert status["legal_coverage_complete"] is False
