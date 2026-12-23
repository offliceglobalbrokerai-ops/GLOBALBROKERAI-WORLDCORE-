from fastapi.testclient import TestClient
import pytest

from worldcore.kernel import Kernel
from worldcore.app import create_app


def test_kernel_config_persists_across_restart(tmp_path):
    database = tmp_path / "kernel-config.sqlite3"
    first = Kernel(database)
    saved = first.config.set("runtime.max_workers", 4)
    assert saved["value"] == 4

    second = Kernel(database)
    assert second.config.get("runtime.max_workers")["value"] == 4
    assert second.config.delete("runtime.max_workers") is True
    assert second.config.get("runtime.max_workers") is None


@pytest.mark.parametrize("key", ["api_token", "database.password", "private_key"])
def test_kernel_config_rejects_secret_keys(tmp_path, key):
    kernel = Kernel(tmp_path / "kernel-config-secrets.sqlite3")
    with pytest.raises(ValueError):
        kernel.config.set(key, "not-a-real-secret")


@pytest.mark.parametrize("value", [
    {"api_token": "placeholder"},
    {"nested": {"password": "placeholder"}},
    "Bearer example-token",
    "ghp_example",
    float("nan"),
])
def test_kernel_config_rejects_secret_like_or_non_finite_values(tmp_path, value):
    kernel = Kernel(tmp_path / "kernel-config-values.sqlite3")
    with pytest.raises(ValueError):
        kernel.config.set("runtime.options", value)


def test_kernel_health_reports_storage_and_dependency_state(tmp_path):
    kernel = Kernel(tmp_path / "kernel-health.sqlite3")
    report = kernel.health.report()
    assert report["status"] == "healthy"
    assert report["checks"]["sqlite"]["integrity"] == "ok"
    assert report["checks"]["module_dependencies"]["ok"] is True
    assert report["checks"]["execution"]["mode"] == "metadata_only"


def test_capability_identifiers_are_bounded_and_strict(tmp_path):
    kernel = Kernel(tmp_path / "kernel-capability-validation.sqlite3")
    kernel.register_module("sample.module", "1.0.0")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "Storage.Read")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "bad capability")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "x" * 129)


def test_kernel_config_and_health_api(tmp_path):
    client = TestClient(create_app(tmp_path / "kernel-api-ops.sqlite3"))
    health = client.get("/kernel/health")
    assert health.status_code == 200
    assert health.json()["checks"]["sqlite"]["ok"] is True

    saved = client.put("/kernel/config/runtime.workers", json={"value": 3})
    assert saved.status_code == 200
    assert saved.json()["value"] == 3
    assert client.get("/kernel/config").json()["settings"][0]["key"] == "runtime.workers"

    rejected = client.put("/kernel/config/runtime.api_token", json={"value": "example"})
    assert rejected.status_code == 422
    assert client.delete("/kernel/config/runtime.workers").json()["deleted"] is True


def test_kernel_audit_chain_is_persistent_and_verifiable(tmp_path):
    database = tmp_path / "kernel-audit.sqlite3"
    first = Kernel(database)
    first.register_module("audit.module", "1.0.0")
    first.enable_module("audit.module")
    first.grant_capability("audit.module", "audit.read")
    assert first.audit_integrity() == {"ok": True, "entries": 3, "invalid_sequence": None}

    second = Kernel(database)
    entries = second.list_audit(10)
    assert len(entries) == 3
    assert entries[0]["action"] == "kernel.capability.granted"
    assert all(len(entry["entry_hash"]) == 64 for entry in entries)
    assert second.audit_integrity()["ok"] is True


def test_kernel_audit_integrity_detects_tampering(tmp_path):
    kernel = Kernel(tmp_path / "kernel-audit-tamper.sqlite3")
    kernel.register_module("audit.module", "1.0.0")
    with kernel.store._connect() as connection:
        connection.execute("UPDATE kernel_audit_log SET payload='{}' WHERE audit_seq=1")
    report = kernel.audit_integrity()
    assert report["ok"] is False
    assert report["invalid_sequence"] == 1


def test_kernel_audit_api_and_config_get(tmp_path):
    client = TestClient(create_app(tmp_path / "kernel-audit-api.sqlite3"))
    saved = client.put("/kernel/config/runtime.workers", json={"value": 2})
    assert saved.status_code == 200
    assert client.get("/kernel/config/runtime.workers").json()["value"] == 2
    assert client.get("/kernel/audit").status_code == 200
    assert client.get("/kernel/audit/integrity").json()["ok"] is True



def test_kernel_audit_integrity_detects_missing_event_projection(tmp_path):
    kernel = Kernel(tmp_path / "kernel-audit-event-missing.sqlite3")
    kernel.register_module("audit.event", "1.0.0")
    with kernel.store._connect() as connection:
        connection.execute("DELETE FROM kernel_events")
    report = kernel.audit_integrity()
    assert report == {"ok": False, "entries": 1, "invalid_sequence": 1}


def test_kernel_audit_integrity_detects_orphan_event_without_audit(tmp_path):
    kernel = Kernel(tmp_path / "kernel-audit-orphan-event.sqlite3")
    with kernel.store._connect() as connection:
        connection.execute(
            """INSERT INTO kernel_events(event_id,event_name,payload,occurred_at)
               VALUES ('orphan-event','kernel.test.orphan','{}','2026-12-23T00:00:00+00:00')"""
        )
    report = kernel.audit_integrity()
    assert report == {"ok": False, "entries": 0, "invalid_sequence": -1}
