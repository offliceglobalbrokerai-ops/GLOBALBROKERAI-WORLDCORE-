"""Hardening regressions for kernel persistence and recovery."""


import sqlite3

import pytest

from worldcore.kernel import Kernel


def test_in_memory_kernel_store_uses_one_persistent_database_connection():
    kernel = Kernel(":memory:")
    kernel.register_module("memory.core", "1.0.0")
    assert [item.module_id for item in kernel.list_modules()] == ["memory.core"]
    assert kernel.store.integrity_check()["ok"] is True


def test_restore_registers_modules_independent_of_alphabetical_order(tmp_path):
    database = tmp_path / "restore-order.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("z_base", "1.0.0")
    kernel.register_module("a_child", "1.0.0", ("z_base",))
    kernel.enable_module("z_base")
    kernel.enable_module("a_child")

    restored = Kernel(database)
    modules = {item.module_id: item for item in restored.list_modules()}
    assert modules["z_base"].state.value == "enabled"
    assert modules["a_child"].state.value == "enabled"


def test_restore_fails_closed_on_orphaned_capability_grant(tmp_path):
    database = tmp_path / "orphan-grant.sqlite3"
    Kernel(database)
    # Simulate an out-of-band writer that explicitly disabled FK enforcement.
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            "INSERT INTO kernel_grants(module_id, capability) VALUES (?, ?)",
            ("missing_module", "files.read"),
        )

    with pytest.raises(RuntimeError, match="integrity check failed"):
        Kernel(database)


def test_audit_integrity_detects_event_journal_tampering(tmp_path):
    kernel = Kernel(tmp_path / "audit-event-tamper.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"value":"tampered"}', event["event_id"]),
        )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "event_audit_mismatch"


def test_append_event_rejects_existing_event_without_audit_record(tmp_path):
    kernel = Kernel(tmp_path / "orphan-event.sqlite3")
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """INSERT INTO kernel_events(event_id, event_name, payload, occurred_at)
               VALUES (?, ?, ?, ?)""",
            ("orphan-event", "kernel.test", "{}", "2026-01-01T00:00:00+00:00"),
        )

    with pytest.raises(RuntimeError, match="without its audit record"):
        kernel.record_event(
            "kernel.test", {}, event_id="orphan-event"
        )



def test_audit_corruption_blocks_future_event_writes(tmp_path):
    kernel = Kernel(tmp_path / "audit-write-fail-closed.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"value":"tampered"}', event["event_id"]),
        )

    with pytest.raises(RuntimeError, match="integrity check failed"):
        kernel.record_event("kernel.test.next", {"value": "new"})



def test_sqlite_integrity_check_detects_foreign_key_violations(tmp_path):
    database = tmp_path / "foreign-key-corruption.sqlite3"
    kernel = Kernel(database)

    # Simulate corruption introduced by an external writer that disabled FK checks.
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            "INSERT INTO kernel_grants(module_id, capability) VALUES (?, ?)",
            ("missing.module", "files.read"),
        )

    report = kernel.store.integrity_check()
    assert report["ok"] is False
    assert report["integrity"] == "ok"
    assert report["foreign_key_violations"]
    with pytest.raises(RuntimeError, match="integrity check failed"):
        Kernel(database)
