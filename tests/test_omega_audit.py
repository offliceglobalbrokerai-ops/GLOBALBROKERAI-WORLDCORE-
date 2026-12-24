"""OMEGA unified audit history API regression tests."""
from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_omega_audit_history_unifies_kernel_and_context_records(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "omega-audit.sqlite3"))

    event = client.post("/omega/modules/worldcore.ai-runtime/disable")
    assert event.status_code == 200
    decision = client.post("/omega/context/decisions", json={
        "subject": "audit.test", "decision": "retain immutable journal",
        "actor": "auditor",
    })
    assert decision.status_code == 201

    history = client.get("/omega/audit/history?limit=100")
    assert history.status_code == 200
    payload = history.json()
    assert payload["source"] == "kernel_audit_log_and_omega_context"
    assert any(row["action"] == "kernel.module.disabled" for row in payload["audit_entries"])
    assert any(row["subject"] == "audit.test" for row in payload["decisions"])
    assert payload["events"]

    integrity = client.get("/omega/audit/integrity")
    assert integrity.status_code == 200
    assert integrity.json()["ok"] is True


def test_omega_audit_history_filters_without_mutating_journal(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "omega-audit-filter.sqlite3"))
    client.post("/omega/context/decisions", json={
        "subject": "filter.target", "decision": "keep", "actor": "auditor",
    })
    all_history = client.get("/omega/audit/history?limit=100").json()
    filtered = client.get("/omega/audit/history?limit=100&actor=auditor&search=filter.target").json()

    assert filtered["decisions"]
    assert all(row["actor"] == "auditor" for row in filtered["decisions"])
    assert len(filtered["audit_entries"]) <= len(all_history["audit_entries"])
    assert client.get("/omega/audit/history?limit=0").status_code == 422
