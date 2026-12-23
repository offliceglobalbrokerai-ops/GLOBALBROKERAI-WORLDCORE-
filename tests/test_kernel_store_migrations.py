"""SQLite schema migration tests for durable kernel executions."""
import sqlite3

import pytest
from concurrent.futures import ThreadPoolExecutor

from worldcore.kernel.store import KernelStore


def test_legacy_execution_table_migrates_without_losing_records(tmp_path):
    database = tmp_path / "legacy-kernel.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE kernel_executions (
            execution_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            module_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN (
                'queued','running','succeeded','failed','interrupted'
            )),
            request_hash TEXT NOT NULL,
            result TEXT,
            error_code TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """INSERT INTO kernel_executions
           (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
           VALUES ('legacy-running','tenant-a','module-a','running',?,'2026-01-01T00:00:00Z','2026-01-01T00:00:01Z')""",
        ("a" * 64,),
    )
    connection.commit()
    connection.close()

    store = KernelStore(database)
    record = store.get_execution("legacy-running")
    assert record is not None
    assert record["status"] == "running"
    assert record["request_hash"] == "a" * 64
    assert record["started_at"] is None

    assert store.transition_execution(
        "legacy-running", "running", "cancelled", "2026-01-01T00:00:02Z",
        error_code="SandboxExecutionCancelled",
    )
    assert store.get_execution("legacy-running")["status"] == "cancelled"


def test_new_execution_table_accepts_cancelled_terminal_state(tmp_path):
    store = KernelStore(tmp_path / "fresh-kernel.sqlite3")
    assert store.create_execution(
        "fresh-execution", "tenant-b", "module-b", "b" * 64, "2026-01-01T00:00:00Z"
    )
    assert store.transition_execution(
        "fresh-execution", "queued", "running", "2026-01-01T00:00:01Z"
    )
    assert store.transition_execution(
        "fresh-execution", "running", "cancelled", "2026-01-01T00:00:02Z",
        error_code="SandboxExecutionCancelled",
    )
    assert store.get_execution("fresh-execution")["status"] == "cancelled"



def test_concurrent_store_startup_serializes_legacy_schema_migration(tmp_path):
    database = tmp_path / "concurrent-legacy-kernel.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE kernel_executions (
            execution_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            module_id TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN (
                'queued','running','succeeded','failed','interrupted'
            )),
            request_hash TEXT NOT NULL,
            result TEXT,
            error_code TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    connection.execute(
        """INSERT INTO kernel_executions
           (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
           VALUES ('concurrent-record','tenant-c','module-c','queued',?,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')""",
        ("c" * 64,),
    )
    connection.commit()
    connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        stores = list(pool.map(lambda _index: KernelStore(database), range(2)))

    assert all(
        store.get_execution("concurrent-record")["status"] == "queued"
        for store in stores
    )
    check = sqlite3.connect(database)
    schema = check.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='kernel_executions'"
    ).fetchone()[0]
    legacy = check.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='kernel_executions_legacy'"
    ).fetchone()[0]
    check.close()
    assert "'cancelled'" in schema
    assert "started_at" in schema
    assert legacy == 0


def test_execution_store_rejects_incomplete_terminal_records(tmp_path):
    store = KernelStore(tmp_path / "terminal-invariants.sqlite3")
    assert store.create_execution("bad-success", "tenant", "module", "d" * 64, "2026-01-01T00:00:00Z")
    assert store.transition_execution("bad-success", "queued", "running", "2026-01-01T00:00:01Z")

    import pytest

    with pytest.raises(ValueError, match="require a result"):
        store.transition_execution("bad-success", "running", "succeeded", "2026-01-01T00:00:02Z")

    assert store.create_execution("bad-failure", "tenant", "module", "e" * 64, "2026-01-01T00:00:00Z")
    assert store.transition_execution("bad-failure", "queued", "running", "2026-01-01T00:00:01Z")
    with pytest.raises(ValueError, match="require an error_code"):
        store.transition_execution("bad-failure", "running", "failed", "2026-01-01T00:00:02Z")

    assert store.create_execution("bad-payload", "tenant", "module", "f" * 64, "2026-01-01T00:00:00Z")
    assert store.transition_execution("bad-payload", "queued", "running", "2026-01-01T00:00:01Z")
    with pytest.raises(ValueError, match="JSON object"):
        store.transition_execution(
            "bad-payload", "running", "succeeded", "2026-01-01T00:00:02Z", result=["not", "an", "object"]
        )


def test_execution_store_rejects_error_code_on_success(tmp_path):
    store = KernelStore(tmp_path / "success-invariants.sqlite3")
    assert store.create_execution("mixed-terminal", "tenant", "module", "1" * 64, "2026-01-01T00:00:00Z")
    assert store.transition_execution("mixed-terminal", "queued", "running", "2026-01-01T00:00:01Z")
    import pytest
    with pytest.raises(ValueError, match="cannot have an error_code"):
        store.transition_execution(
            "mixed-terminal", "running", "succeeded", "2026-01-01T00:00:02Z",
            result={"ok": True}, error_code="unexpected",
        )


def test_recovery_requires_valid_timezone_aware_iso_timestamps(tmp_path):
    import pytest

    store = KernelStore(tmp_path / "recovery-timestamps.sqlite3")
    for value in ("", "not-a-timestamp", "2026-12-18T10:00:00"):
        with pytest.raises(ValueError):
            store.recover_interrupted_executions(
                "2026-12-18T12:00:00+00:00", older_than=value
            )
        with pytest.raises(ValueError):
            store.recover_interrupted_executions(
                value, older_than="2026-12-18T10:00:00+00:00"
            )


def test_recovery_accepts_utc_z_timestamp(tmp_path):
    store = KernelStore(tmp_path / "recovery-zulu.sqlite3")
    assert store.recover_interrupted_executions(
        "2026-12-18T12:00:00Z", older_than="2026-12-18T10:00:00Z"
    ) == 0


def test_store_enables_foreign_keys_and_cascades_tenant_grants(tmp_path):
    store = KernelStore(tmp_path / "foreign-keys.sqlite3")
    store.save_module("module-a", "1.0.0", "registered", ())
    store.save_tenant_grant("tenant.alpha", "module-a", "plugin.execute")

    connection = store._connect()
    try:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        connection.execute("DELETE FROM kernel_modules WHERE module_id='module-a'")
        remaining = connection.execute(
            "SELECT COUNT(*) FROM kernel_tenant_grants WHERE module_id='module-a'"
        ).fetchone()[0]
        assert remaining == 0
    finally:
        connection.close()


def test_store_rejects_tenant_grant_for_unknown_module(tmp_path):
    store = KernelStore(tmp_path / "foreign-key-reject.sqlite3")
    connection = store._connect()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO kernel_tenant_grants(tenant_id,module_id,capability) VALUES (?,?,?)",
                ("tenant.alpha", "missing-module", "plugin.execute"),
            )
    finally:
        connection.close()


def test_integrity_check_detects_legacy_foreign_key_violations(tmp_path):
    database = tmp_path / "orphan-tenant-grant.sqlite3"
    store = KernelStore(database)
    raw = sqlite3.connect(database)
    try:
        raw.execute("PRAGMA foreign_keys = OFF")
        raw.execute(
            "INSERT INTO kernel_tenant_grants(tenant_id,module_id,capability) VALUES (?,?,?)",
            ("tenant.alpha", "missing-module", "plugin.execute"),
        )
        raw.commit()
    finally:
        raw.close()

    report = store.integrity_check()
    assert report["integrity"] == "ok"
    assert report["foreign_key_errors"] == 1
    assert report["ok"] is False


def test_online_backup_is_consistent_and_preserves_audit_chain(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backups" / "kernel-backup.sqlite3"
    kernel = KernelStore(source)
    kernel.save_module_with_event(
        "backup-module", "1.0.0", "registered", (),
        event_id="backup-module-registered",
        event_name="kernel.module.registered",
        payload={"module_id": "backup-module", "version": "1.0.0"},
        occurred_at="2026-01-01T00:00:00+00:00",
    )
    report = kernel.backup_to(destination)
    assert report["ok"] is True
    assert report["integrity"] == "ok"
    assert report["audit"]["ok"] is True
    assert report["counts"]["modules"] == 1
    assert KernelStore(destination).audit_integrity()["ok"] is True


def test_backup_never_overwrites_existing_destination(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "existing-backup.sqlite3"
    destination.write_bytes(b"keep this file")
    kernel = KernelStore(source)
    with pytest.raises(FileExistsError):
        kernel.backup_to(destination)
    assert destination.read_bytes() == b"keep this file"


def test_failed_backup_verification_removes_only_new_destination(tmp_path, monkeypatch):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "bad-backup.sqlite3"
    kernel = KernelStore(source)
    monkeypatch.setattr(
        kernel, "_audit_integrity_connection",
        lambda _connection: {"ok": False, "entries": 0, "invalid_sequence": 1},
    )
    with pytest.raises(RuntimeError, match="backup verification failed"):
        kernel.backup_to(destination)
    assert not destination.exists()


def test_legacy_module_registry_migrates_dependency_constraints_additively(tmp_path):
    database = tmp_path / "legacy-module-registry.sqlite3"
    raw = sqlite3.connect(database)
    raw.execute(
        """CREATE TABLE kernel_modules (
            module_id TEXT PRIMARY KEY,
            version TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('registered','enabled','disabled')),
            dependencies TEXT NOT NULL DEFAULT '[]'
        )"""
    )
    raw.execute(
        "INSERT INTO kernel_modules(module_id,version,state,dependencies) VALUES (?,?,?,?)",
        ("legacy-base", "1.0.0", "registered", "[]"),
    )
    raw.commit()
    raw.close()

    store = KernelStore(database)
    modules = store.list_modules()
    assert modules == [{
        "module_id": "legacy-base",
        "version": "1.0.0",
        "state": "registered",
        "dependencies": (),
        "dependency_constraints": (),
    }]


def test_backup_rejects_live_database_as_its_own_destination(tmp_path):
    database = tmp_path / "live.sqlite3"
    store = KernelStore(database)
    with pytest.raises(ValueError, match="differ from the live database"):
        store.backup_to(database)


def test_backup_requires_a_file_backed_database():
    store = KernelStore(":memory:")
    with pytest.raises(ValueError, match="file-backed"):
        store.backup_to("backup.sqlite3")


def test_restore_from_backup_verifies_and_restores_to_new_path(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "verified-backup.sqlite3"
    restored = tmp_path / "restore" / "kernel.sqlite3"
    kernel = KernelStore(source)
    kernel.save_module_with_event(
        "restore-module", "1.0.0", "registered", (),
        event_id="restore-module-registered",
        event_name="kernel.module.registered",
        payload={"module_id": "restore-module", "version": "1.0.0"},
        occurred_at="2026-01-01T00:00:00+00:00",
    )
    kernel.backup_to(backup)

    report = KernelStore.restore_from_backup(backup, restored)
    assert report["ok"] is True
    assert KernelStore(restored).list_modules()[0]["module_id"] == "restore-module"
    assert KernelStore(restored).audit_integrity()["ok"] is True


def test_restore_refuses_corrupt_audit_backup_without_creating_destination(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "corrupt-backup.sqlite3"
    destination = tmp_path / "restore.sqlite3"
    kernel = KernelStore(source)
    kernel.append_event(
        "event-1", "kernel.test", {"value": "original"},
        "2026-01-01T00:00:00+00:00",
    )
    kernel.backup_to(backup)

    raw = sqlite3.connect(backup)
    raw.execute(
        "UPDATE kernel_events SET payload=? WHERE event_id=?",
        ('{"value":"tampered"}', "event-1"),
    )
    raw.commit()
    raw.close()

    with pytest.raises(ValueError, match="backup verification failed"):
        KernelStore.restore_from_backup(backup, destination)
    assert not destination.exists()


def test_restore_never_overwrites_existing_destination(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "existing.sqlite3"
    KernelStore(source).backup_to(backup)
    destination.write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        KernelStore.restore_from_backup(backup, destination)
    assert destination.read_bytes() == b"keep"
