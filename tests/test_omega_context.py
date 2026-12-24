"""OMEGA context intelligence persistence and API regression tests."""
import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane
from worldcore.omega_context import OmegaContextStore


def test_context_decisions_persist_and_detect_changed_decision(tmp_path):
    database = tmp_path / "context.sqlite3"
    store = OmegaContextStore(database)
    first = store.record_decision("module:payments", "disabled", "Risk review")
    second = store.record_decision("module:payments", "enabled", "New review")

    assert first["conflict"] is None
    assert second["conflict"]["status"] == "open"
    assert second["conflict"]["severity"] == "high"

    restored = OmegaContextStore(database)
    decisions = restored.list_decisions("module:payments")
    assert len(decisions) == 2
    assert decisions[0]["decision"] == "enabled"
    assert restored.list_conflicts("open")[0]["source_id"] == second["decision_id"]


def test_module_relations_are_idempotent_and_queryable(tmp_path):
    store = OmegaContextStore(tmp_path / "relations.sqlite3")
    first = store.link_modules("worldcore.omega", "worldcore.identity", "supervises")
    second = store.link_modules("worldcore.omega", "worldcore.identity", "supervises")

    assert first["relation_id"] == second["relation_id"]
    assert store.list_module_relations("worldcore.identity")[0]["source_module"] == "worldcore.omega"
    with pytest.raises(ValueError):
        store.link_modules("worldcore.omega", "worldcore.omega", "depends_on")


def test_agent_reviews_and_conflict_resolution_are_persistent(tmp_path):
    database = tmp_path / "reviews.sqlite3"
    store = OmegaContextStore(database)
    review = store.record_agent_review(
        "task-1", "agent-15", "needs_revision", "Missing regression evidence",
        [{"kind": "test_report", "reference": "local-run-required"}],
    )
    conflict = store.create_conflict("API contract", "Two modules declare incompatible payloads", "critical")
    resolved = store.resolve_conflict(conflict["conflict_id"], "Contracts reconciled", "resolved")

    restored = OmegaContextStore(database)
    assert restored.list_agent_reviews("task-1")[0]["review_id"] == review["review_id"]
    assert resolved["status"] == "resolved"
    assert restored.list_conflicts("open") == []
    assert restored.summary() == {
        "decisions": 0, "module_relations": 0, "agent_reviews": 1, "open_conflicts": 0
    }


def test_omega_review_requires_existing_task_and_success_before_acceptance(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-review.sqlite3"))
    task = omega.agent_fleet.store.create_task("task-review", "agent-15", "Run regression tests")

    with pytest.raises(ValueError, match="Only a succeeded task"):
        omega.review_agent_task(task["task_id"], "accepted")
    with pytest.raises(KeyError, match="not found"):
        omega.review_agent_task("missing-task", "needs_revision")


def test_omega_context_api_records_decisions_relations_and_conflicts(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "omega-context-api.sqlite3"))

    decision = client.post("/omega/context/decisions", json={
        "subject": "worldcore.identity", "decision": "keep local-first",
        "rationale": "Preserve offline operation", "actor": "operator",
    })
    assert decision.status_code == 201
    assert decision.json()["conflict"] is None

    changed = client.post("/omega/context/decisions", json={
        "subject": "worldcore.identity", "decision": "remote-only",
        "rationale": "Conflicting proposal", "actor": "operator",
    })
    assert changed.status_code == 201
    assert changed.json()["conflict"]["status"] == "open"

    relation = client.post("/omega/context/module-relations", json={
        "source_module": "worldcore.omega", "target_module": "worldcore.identity",
        "relation": "supervises", "rationale": "Central coordination",
    })
    assert relation.status_code == 201
    assert len(client.get("/omega/context/module-relations").json()["relations"]) == 1
    assert len(client.get("/omega/context/conflicts?status=open").json()["conflicts"]) == 1
    assert client.get("/omega/status").json()["context_intelligence"]["open_conflicts"] == 1


def test_context_store_rejects_invalid_conflict_transitions(tmp_path):
    store = OmegaContextStore(tmp_path / "invalid-conflict.sqlite3")
    with pytest.raises(ValueError):
        store.create_conflict("x", "y", "extreme")
    conflict = store.create_conflict("x", "y")
    store.resolve_conflict(conflict["conflict_id"], "done")
    with pytest.raises(ValueError, match="no longer open"):
        store.resolve_conflict(conflict["conflict_id"], "again")


def test_context_store_supports_in_memory_database():
    store = OmegaContextStore(":memory:")
    saved = store.record_decision("omega", "review_only")
    assert store.list_decisions("omega")[0]["decision_id"] == saved["decision_id"]


def test_omega_module_graph_uses_live_kernel_dependencies(tmp_path):
    kernel = Kernel(tmp_path / "module-graph.sqlite3")
    kernel.register_module("worldcore.crm", "1.0.0", ("worldcore.identity",))
    omega = OmegaControlPlane(kernel)
    graph = omega.module_dependency_graph()

    assert {"module_id": "worldcore.crm", "version": "1.0.0", "state": "registered"} in graph["nodes"]
    assert {
        "source_module": "worldcore.crm",
        "target_module": "worldcore.identity",
        "relation": "depends_on",
    } in graph["edges"]
