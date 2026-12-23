"""Kernel SQLite connection invariants."""

import sqlite3

import pytest

from worldcore.kernel.store import KernelStore


def test_kernel_store_enables_foreign_keys_on_every_connection(tmp_path):
    store = KernelStore(tmp_path / "kernel.sqlite3")

    with store._connect() as connection:
        enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        assert enabled == 1

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO kernel_execution_dependencies (execution_id, depends_on_execution_id, created_at) VALUES ('missing-child', 'missing-parent', '2026-12-22T00:00:00+00:00')"
            )


def test_kernel_store_foreign_keys_remain_enabled_after_reopening(tmp_path):
    path = tmp_path / "kernel.sqlite3"
    KernelStore(path)
    reopened = KernelStore(path)

    with reopened._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1



def test_integrity_check_reports_existing_foreign_key_violations(tmp_path):
    path = tmp_path / "kernel-with-orphan.sqlite3"
    store = KernelStore(path)

    # Simulate a legacy or externally modified database written without FK enforcement.
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA foreign_keys = OFF")
        connection.execute(
            "INSERT INTO kernel_execution_dependencies "
            "(execution_id, depends_on_execution_id, created_at) "
            "VALUES ('missing-child', 'missing-parent', '2026-12-22T00:00:00+00:00')"
        )

    result = store.integrity_check()
    assert result["ok"] is False
    assert result["integrity"] == "ok"
    assert result["foreign_key_violations"]
    assert result["foreign_key_violations"][0]["table"] == "kernel_execution_dependencies"
