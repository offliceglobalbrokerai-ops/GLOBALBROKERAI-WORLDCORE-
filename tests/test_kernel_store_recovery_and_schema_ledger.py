"""Crash-safe kernel database recovery and schema history tests."""
import sqlite3

import pytest

from worldcore.kernel.store import KernelStore


def test_kernel_schema_baseline_is_versioned_and_idempotent(tmp_path):
    database = tmp_path / "kernel.sqlite3"

    KernelStore(database)
    first = sqlite3.connect(database)
    row = first.execute(
        "SELECT version,name,checksum FROM kernel_schema_migrations"
    ).fetchone()
    first.close()

    assert row[0] == 1
    assert row[1] == "kernel_store_schema_baseline_v1"
    assert len(row[2]) == 64

    KernelStore(database)
    second = sqlite3.connect(database)
    rows = second.execute(
        "SELECT version,name,checksum FROM kernel_schema_migrations"
    ).fetchall()
    second.close()
    assert rows == [row]


def test_kernel_schema_history_mismatch_fails_closed(tmp_path):
    database = tmp_path / "tampered-schema-history.sqlite3"
    KernelStore(database)

    connection = sqlite3.connect(database)
    connection.execute(
        "UPDATE kernel_schema_migrations SET checksum=? WHERE version=1",
        ("0" * 64,),
    )
    connection.commit()
    connection.close()

    with pytest.raises(RuntimeError, match="migration history is inconsistent"):
        KernelStore(database)


def test_recovery_check_verifies_backup_without_changing_live_database(tmp_path):
    database = tmp_path / "live.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    store = KernelStore(database)
    store.save_module("recovery-module", "1.0.0", "registered", ())
    store.backup_to(backup)

    report = KernelStore.recovery_check(backup)

    assert report["ok"] is True
    assert report["integrity"] == "ok"
    assert report["counts"]["modules"] == 1
    assert store.list_modules()[0]["module_id"] == "recovery-module"


def test_recovery_check_returns_safe_failure_for_invalid_backup(tmp_path):
    invalid = tmp_path / "not-a-database.sqlite3"
    invalid.write_bytes(b"not sqlite")

    report = KernelStore.recovery_check(invalid)

    assert report["ok"] is False
    assert report["error"] in {"DatabaseError", "OperationalError"}
    assert "not sqlite" not in repr(report)


def test_atomic_restore_publishes_only_verified_database(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "restored" / "kernel.sqlite3"
    store = KernelStore(source)
    store.save_module("restore-safe", "1.0.0", "registered", ())
    store.backup_to(backup)

    report = KernelStore.restore_from_backup(backup, destination)

    assert report["ok"] is True
    restored = KernelStore(destination)
    assert restored.list_modules()[0]["module_id"] == "restore-safe"
    assert restored.integrity_check()["ok"] is True
    assert list(destination.parent.glob(".kernel.sqlite3.restore-*.tmp")) == []


def test_atomic_restore_keeps_existing_destination_untouched(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "existing.sqlite3"
    KernelStore(source).backup_to(backup)
    destination.write_bytes(b"preserve-existing-file")

    with pytest.raises(FileExistsError):
        KernelStore.restore_from_backup(backup, destination)

    assert destination.read_bytes() == b"preserve-existing-file"
    assert list(tmp_path.glob(".existing.sqlite3.restore-*.tmp")) == []
