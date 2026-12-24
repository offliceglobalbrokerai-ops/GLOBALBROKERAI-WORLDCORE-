"""Regression tests for SQLite connection ownership and in-memory stores."""

import pytest

from worldcore.kernel.store import KernelStore


def test_in_memory_store_persists_across_operations() -> None:
    store = KernelStore(":memory:")

    store.save_module("core", "1.0.0", "registered", ())
    store.save_grant("core", "storage.read")

    assert store.list_modules() == [
        {
            "module_id": "core",
            "version": "1.0.0",
            "state": "registered",
            "dependencies": (),
            "dependency_constraints": (),
        }
    ]
    assert store.list_grants() == [("core", "storage.read")]


def test_connection_context_rolls_back_on_error(tmp_path) -> None:
    store = KernelStore(tmp_path / "kernel.sqlite3")

    with pytest.raises(RuntimeError, match="abort transaction"):
        with store._lock, store._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_modules(module_id, version, state, dependencies)
                   VALUES (?, ?, ?, ?)""",
                ("rolled-back", "1.0.0", "registered", "[]"),
            )
            raise RuntimeError("abort transaction")

    assert store.list_modules() == []



def test_recovery_clears_stale_worker_ownership_and_heartbeat(tmp_path) -> None:
    store = KernelStore(tmp_path / "recovery.sqlite3")
    store.create_execution(
        "stale-job", "tenant.example", "plugin.sample", "a" * 64,
        "2026-12-20T10:00:00+00:00",
    )
    assert store.claim_execution(
        "stale-job", "worker-old",
        "2026-12-20T10:00:01+00:00",
        "2026-12-20T10:00:30+00:00",
    )

    recovered = store.recover_interrupted_executions(
        "2026-12-20T10:02:00+00:00",
        older_than="2026-12-20T10:01:00+00:00",
    )

    record = store.get_execution("stale-job")
    assert recovered == 1
    assert record is not None
    assert record["status"] == "interrupted"
    assert record["owner_token"] is None
    assert record["heartbeat_at"] is None
    assert record["lease_expires_at"] is None



def test_in_memory_store_close_is_idempotent_and_rejects_reuse() -> None:
    store = KernelStore(":memory:")
    store.save_module("core", "1.0.0", "registered", ())

    store.close()
    store.close()

    with pytest.raises(RuntimeError, match="kernel store is closed"):
        store.list_modules()


def test_store_context_manager_closes_in_memory_database() -> None:
    with KernelStore(":memory:") as store:
        store.save_module("core", "1.0.0", "registered", ())

    with pytest.raises(RuntimeError, match="kernel store is closed"):
        store.list_modules()
