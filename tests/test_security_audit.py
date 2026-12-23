"""Security audit journal tests."""
import sqlite3

from worldcore.kernel.security_audit import SecurityAuditStore


def record(store, outcome="allow"):
    return store.record(
        actor_id="user.1", tenant_id="tenant.1", module_id="module.files",
        plugin_id="plugin.docs", action="files.read", outcome=outcome,
        reason_code="capability_granted", execution_id="exec.1",
    )


def test_hash_chain_verifies_and_persists(tmp_path):
    path = tmp_path / "audit.db"
    store = SecurityAuditStore(path)
    record(store)
    record(store, "deny")
    assert store.verify_chain() == {"valid": True, "checked": 2, "events": 2}
    assert SecurityAuditStore(path).verify_chain()["valid"] is True


def test_tampering_is_detected(tmp_path):
    store = SecurityAuditStore(tmp_path / "audit.db")
    record(store)
    with sqlite3.connect(store.path) as connection:
        connection.execute(
            "UPDATE security_audit_events SET reason_code='rewritten' WHERE event_id=1"
        )
    assert store.verify_chain()["valid"] is False


def test_audit_contains_no_payload(tmp_path):
    store = SecurityAuditStore(tmp_path / "audit.db")
    record(store)
    event = store.list_events()[0]
    assert "payload" not in event
    assert event["outcome"] == "allow"


def test_invalid_audit_data_is_rejected(tmp_path):
    store = SecurityAuditStore(tmp_path / "audit.db")
    try:
        record(store, "maybe")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid outcome accepted")
