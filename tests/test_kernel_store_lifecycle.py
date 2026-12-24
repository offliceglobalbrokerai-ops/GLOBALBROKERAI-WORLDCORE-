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
