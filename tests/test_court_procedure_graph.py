from datetime import date

import pytest

from worldcore.court_procedure_graph import (
    CourtProcedureGraph, DecisionNode, ProcedureEdge, ProcedureEvent,
    ProcedureGraphError,
)

HASH = "a" * 64


def node(identifier):
    return DecisionNode(identifier, "CZ", "court-1", "judgment",
                        "trace-1", "https://example.test/decision",
                        HASH, "unverified")


def edge(identifier="edge-1", source="d1", target="d2"):
    return ProcedureEdge(identifier, source, target, "appeal_of",
                         "trace-appeal", "paragraph 1", "verified",
                         date(2024, 1, 1))


def test_nodes_edges_and_events_form_a_history():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    graph.add_decision(node("d2"))
    graph.add_edge(edge())
    graph.add_event(ProcedureEvent("event-1", "d2", "appellate_decision",
                                   date(2024, 1, 1), "trace-appeal",
                                   "decision header", "verified", "affirmed"))
    history = graph.get_decision_history("d2")
    assert history["incoming_relations"][0]["relation_type"] == "appeal_of"
    assert history["events"][0]["outcome_code"] == "affirmed"
    assert history["appeal_admissibility_determined"] is False


def test_identical_node_import_is_idempotent():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    graph.add_decision(node("d1"))
    assert graph.coverage_status()["decision_nodes"] == 1


def test_conflicting_decision_id_rejected():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    changed = DecisionNode("d1", "CZ", "court-2", "judgment",
                           "trace-1", "https://example.test/decision",
                           HASH, "unverified")
    with pytest.raises(ProcedureGraphError):
        graph.add_decision(changed)


def test_edge_requires_both_decision_nodes():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    with pytest.raises(ProcedureGraphError):
        graph.add_edge(edge())


def test_self_edge_and_unknown_relation_rejected():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    with pytest.raises(ProcedureGraphError):
        graph.add_edge(edge(source="d1", target="d1"))
    graph.add_decision(node("d2"))
    bad = ProcedureEdge("bad", "d1", "d2", "invented",
                        "trace", "locator", "verified")
    with pytest.raises(ProcedureGraphError):
        graph.add_edge(bad)


def test_bad_hash_and_naive_event_date_rejected():
    graph = CourtProcedureGraph()
    bad = DecisionNode("d1", "CZ", "court", "judgment",
                       "trace", "https://example.test", "not-a-hash")
    with pytest.raises(ProcedureGraphError):
        graph.add_decision(bad)
    graph.add_decision(node("d1"))
    with pytest.raises(ProcedureGraphError):
        graph.add_event(ProcedureEvent("e1", "d1", "appeal_filed",
                                       "not-a-date", "trace", "locator",
                                       "verified"))


def test_conflicting_duplicate_edge_rejected():
    graph = CourtProcedureGraph()
    graph.add_decision(node("d1"))
    graph.add_decision(node("d2"))
    graph.add_edge(edge())
    conflict = ProcedureEdge("edge-1", "d1", "d2", "appeal_of",
                             "trace-appeal", "different locator", "verified",
                             date(2024, 1, 1))
    with pytest.raises(ProcedureGraphError):
        graph.add_edge(conflict)


def test_events_require_existing_decision():
    graph = CourtProcedureGraph()
    with pytest.raises(ProcedureGraphError):
        graph.add_event(ProcedureEvent("e1", "missing", "appeal_filed",
                                       None, "trace", "locator", "unknown"))


def test_coverage_never_claims_complete():
    status = CourtProcedureGraph().coverage_status()
    assert status["appeal_graph_complete"] is False
    assert status["national_decision_coverage_complete"] is False
