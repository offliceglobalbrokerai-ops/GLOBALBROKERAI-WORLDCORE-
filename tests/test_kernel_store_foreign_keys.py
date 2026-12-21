"""SQLite foreign-key enforcement and integrity reporting tests."""

import sqlite3

import pytest

from worldcore.kernel.store import KernelStore


def test_every_store_connection_enables_foreign_keys(tmp_path):
    store = KernelStore(tmp_path / "kernel.sqlite3")

    with store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """INSERT INTO kernel_execution_dependencies
                   (execution_id, depends_on_execution_id, created_at)
                   VALUES (?, ?, ?)""",
                ("missing-child", "missing-parent", "2026-12-21T12:00:00+00:00"),
            )


def test_integrity_check_reports_foreign_key_status(tmp_path):
    store = KernelStore(tmp_path / "kernel.sqlite3")

    result = store.integrity_check()

    assert result["ok"] is True
    assert result["integrity"] == "ok"
    assert result["foreign_key_violations"] == []
