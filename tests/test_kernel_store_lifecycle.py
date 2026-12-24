"""Regression tests for SQLite connection ownership and in-memory stores."""

import sqlite3
from pathlib import Path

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


def test_audit_and_integrity_checks_use_managed_connections(tmp_path) -> None:
    store = KernelStore(tmp_path / "audit.sqlite3")
    store.save_module("core", "1.0.0", "registered", ())

    assert store.audit_integrity()["ok"] is True
    integrity = store.integrity_check()
    assert integrity["ok"] is True
    assert integrity["integrity"] == "ok"
    assert integrity["counts"]["modules"] == 1


def test_backup_uses_managed_source_connection(tmp_path) -> None:
    store = KernelStore(tmp_path / "live.sqlite3")
    store.save_module("core", "1.0.0", "registered", ())

    backup = store.backup_to(tmp_path / "backup.sqlite3")

    assert backup["ok"] is True
    assert backup["integrity"] == "ok"
    assert backup["counts"]["modules"] == 1


def test_only_one_worker_can_claim_execution_across_store_instances(tmp_path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    database = tmp_path / "workers.sqlite3"
    first = KernelStore(database)
    second = KernelStore(database)
    first.create_execution(
        "shared-job", "tenant.example", "plugin.sample", "b" * 64,
        "2026-12-20T10:00:00+00:00",
    )

    def claim(store: KernelStore, owner: str) -> bool:
        return store.claim_execution(
            "shared-job", owner,
            "2026-12-20T10:00:01+00:00",
            "2026-12-20T10:05:00+00:00",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda args: claim(*args),
            [(first, "worker-a"), (second, "worker-b")],
        ))

    assert sorted(results) == [False, True]
    record = first.get_execution("shared-job")
    assert record is not None
    assert record["owner_token"] in {"worker-a", "worker-b"}


def test_recovery_preserves_fresh_lease_and_is_idempotent(tmp_path) -> None:
    store = KernelStore(tmp_path / "recovery-boundary.sqlite3")
    for execution_id in ("expired-job", "fresh-job"):
        store.create_execution(
            execution_id, "tenant.example", "plugin.sample", "c" * 64,
            "2026-12-20T10:00:00+00:00",
        )
    assert store.claim_execution(
        "expired-job", "worker-old",
        "2026-12-20T10:00:01+00:00",
        "2026-12-20T10:00:30+00:00",
    )
    assert store.claim_execution(
        "fresh-job", "worker-current",
        "2026-12-20T10:01:50+00:00",
        "2026-12-20T10:10:00+00:00",
    )

    recovered = store.recover_interrupted_executions(
        "2026-12-20T10:02:00+00:00",
        older_than="2026-12-20T10:01:00+00:00",
    )

    assert recovered == 1
    assert store.get_execution("expired-job")["status"] == "interrupted"
    fresh = store.get_execution("fresh-job")
    assert fresh is not None
    assert fresh["status"] == "running"
    assert fresh["owner_token"] == "worker-current"
    assert store.recover_interrupted_executions(
        "2026-12-20T10:03:00+00:00",
        older_than="2026-12-20T10:01:00+00:00",
    ) == 0


def test_owned_terminal_transition_clears_all_lease_metadata(tmp_path) -> None:
    store = KernelStore(tmp_path / "owned-transition.sqlite3")
    store.create_execution(
        "owned-job", "tenant.example", "plugin.sample", "d" * 64,
        "2026-12-20T10:00:00+00:00",
    )
    assert store.claim_execution(
        "owned-job", "worker-a",
        "2026-12-20T10:00:01+00:00",
        "2026-12-20T10:05:00+00:00",
    )

    assert store.transition_execution_owned(
        "owned-job", "worker-a", "running", "succeeded",
        "2026-12-20T10:00:30+00:00", result={"ok": True},
    )

    record = store.get_execution("owned-job")
    assert record is not None
    assert record["status"] == "succeeded"
    assert record["owner_token"] is None
    assert record["heartbeat_at"] is None
    assert record["lease_expires_at"] is None


def test_generic_transition_cannot_finish_an_owned_running_execution(tmp_path) -> None:
    store = KernelStore(tmp_path / "owned-guard.sqlite3")
    store.create_execution(
        "protected-job", "tenant.example", "plugin.sample", "e" * 64,
        "2026-12-20T10:00:00+00:00",
    )
    assert store.claim_execution(
        "protected-job", "worker-a",
        "2026-12-20T10:00:01+00:00",
        "2026-12-20T10:05:00+00:00",
    )

    assert not store.transition_execution(
        "protected-job", "running", "failed",
        "2026-12-20T10:00:30+00:00", error_code="manual_override",
    )

    record = store.get_execution("protected-job")
    assert record is not None
    assert record["status"] == "running"
    assert record["owner_token"] == "worker-a"


def test_execution_schema_migration_preserves_retry_and_dependency_relations(tmp_path) -> None:
    database = tmp_path / "legacy-kernel.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA foreign_keys = ON")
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
            updated_at TEXT NOT NULL,
            started_at TEXT,
            owner_token TEXT,
            heartbeat_at TEXT,
            lease_expires_at TEXT
        )"""
    )
    for execution_id, status in (
        ("parent", "failed"), ("retry", "queued"), ("dependent", "queued")
    ):
        connection.execute(
            """INSERT INTO kernel_executions
               (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                execution_id, "tenant.example", "plugin.sample", status,
                "f" * 64, "2026-12-20T10:00:00+00:00",
                "2026-12-20T10:00:00+00:00",
            ),
        )
    connection.execute(
        """CREATE TABLE kernel_execution_retries (
            parent_execution_id TEXT PRIMARY KEY,
            retry_execution_id TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            FOREIGN KEY(parent_execution_id) REFERENCES kernel_executions(execution_id),
            FOREIGN KEY(retry_execution_id) REFERENCES kernel_executions(execution_id)
        )"""
    )
    connection.execute(
        """CREATE TABLE kernel_execution_dependencies (
            execution_id TEXT NOT NULL,
            depends_on_execution_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(execution_id, depends_on_execution_id),
            FOREIGN KEY(execution_id) REFERENCES kernel_executions(execution_id),
            FOREIGN KEY(depends_on_execution_id) REFERENCES kernel_executions(execution_id)
        )"""
    )
    connection.execute(
        "INSERT INTO kernel_execution_retries VALUES (?,?,?)",
        ("parent", "retry", "2026-12-20T10:01:00+00:00"),
    )
    connection.execute(
        "INSERT INTO kernel_execution_dependencies VALUES (?,?,?)",
        ("dependent", "parent", "2026-12-20T10:02:00+00:00"),
    )
    connection.commit()
    connection.close()

    store = KernelStore(database)

    with sqlite3.connect(database) as migrated:
        retry_rows = migrated.execute(
            "SELECT parent_execution_id,retry_execution_id,created_at FROM kernel_execution_retries"
        ).fetchall()
        dependency_rows = migrated.execute(
            "SELECT execution_id,depends_on_execution_id,created_at FROM kernel_execution_dependencies"
        ).fetchall()
        foreign_key_errors = migrated.execute("PRAGMA foreign_key_check").fetchall()
        execution_schema = migrated.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='kernel_executions'"
        ).fetchone()[0]

    assert retry_rows == [("parent", "retry", "2026-12-20T10:01:00+00:00")]
    assert dependency_rows == [("dependent", "parent", "2026-12-20T10:02:00+00:00")]
    assert foreign_key_errors == []
    assert "'cancelled'" in execution_schema
    assert store.integrity_check()["ok"] is True


def test_generic_transition_cannot_bypass_atomic_worker_claim(tmp_path) -> None:
    store = KernelStore(tmp_path / "claim-required.sqlite3")
    store.create_execution(
        "unclaimed-job", "tenant.example", "plugin.sample", "a" * 64,
        "2026-12-20T10:00:00+00:00",
    )

    with pytest.raises(ValueError, match="claim_execution"):
        store.transition_execution(
            "unclaimed-job", "queued", "running",
            "2026-12-20T10:00:01+00:00",
        )

    record = store.get_execution("unclaimed-job")
    assert record is not None
    assert record["status"] == "queued"
    assert record["owner_token"] is None


def test_worker_claim_enforces_execution_dependencies_atomically(tmp_path) -> None:
    store = KernelStore(tmp_path / "dependency-claim.sqlite3")
    for execution_id in ("prerequisite", "dependent"):
        store.create_execution(
            execution_id, "tenant.example", "plugin.sample", "b" * 64,
            "2026-12-20T10:00:00+00:00",
        )
    assert store.add_execution_dependency(
        "dependent", "prerequisite", "2026-12-20T10:00:01+00:00"
    )

    assert not store.claim_execution(
        "dependent", "worker-dependent",
        "2026-12-20T10:00:02+00:00",
        "2026-12-20T10:05:00+00:00",
    )
    assert store.claim_execution(
        "prerequisite", "worker-prerequisite",
        "2026-12-20T10:00:03+00:00",
        "2026-12-20T10:05:00+00:00",
    )
    assert store.transition_execution_owned(
        "prerequisite", "worker-prerequisite", "running", "succeeded",
        "2026-12-20T10:00:30+00:00", result={"ready": True},
    )
    assert store.claim_execution(
        "dependent", "worker-dependent",
        "2026-12-20T10:00:31+00:00",
        "2026-12-20T10:05:00+00:00",
    )


def test_recovery_rejects_cutoff_later_than_recovery_time(tmp_path) -> None:
    store = KernelStore(tmp_path / "recovery-time-order.sqlite3")
    with pytest.raises(ValueError, match="older_than must not be later"):
        store.recover_interrupted_executions(
            "2026-12-20T10:00:00+00:00",
            older_than="2026-12-20T10:00:01+00:00",
        )


def test_owned_completion_cannot_precede_worker_heartbeat(tmp_path) -> None:
    store = KernelStore(tmp_path / "heartbeat-order.sqlite3")
    store.create_execution(
        "chronology-job", "tenant.example", "plugin.sample", "c" * 64,
        "2026-12-20T10:00:00+00:00",
    )
    assert store.claim_execution(
        "chronology-job", "worker-a",
        "2026-12-20T10:00:10+00:00",
        "2026-12-20T10:05:00+00:00",
    )

    assert not store.transition_execution_owned(
        "chronology-job", "worker-a", "running", "succeeded",
        "2026-12-20T10:00:09+00:00", result={"ok": True},
    )
    record = store.get_execution("chronology-job")
    assert record is not None
    assert record["status"] == "running"
    assert record["owner_token"] == "worker-a"


def test_constructor_closes_memory_connection_when_initialization_fails(monkeypatch) -> None:
    real_connect = sqlite3.connect
    inner = real_connect(":memory:")

    class TrackingConnection:
        closed = False

        def close(self) -> None:
            self.closed = True
            inner.close()

    tracked = TrackingConnection()

    def fail_initialize(self) -> None:
        raise RuntimeError("schema initialization failed")

    monkeypatch.setattr(sqlite3, "connect", lambda *args, **kwargs: tracked)
    monkeypatch.setattr(KernelStore, "_initialize", fail_initialize)

    with pytest.raises(RuntimeError, match="schema initialization failed"):
        KernelStore(":memory:")

    assert tracked.closed is True


def test_database_path_expands_home_directory_consistently(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    store = KernelStore("~/kernel-data/store.sqlite3")

    expected = tmp_path / "kernel-data" / "store.sqlite3"
    assert store.database_path == str(expected)
    assert expected.is_file()
    assert store.integrity_check()["ok"] is True


def test_recovery_lock_rejects_a_second_store_instance(tmp_path) -> None:
    first = KernelStore(tmp_path / "recovery-lock.sqlite3")
    second = KernelStore(tmp_path / "recovery-lock.sqlite3")

    with first.exclusive_recovery_lock():
        with pytest.raises(RuntimeError, match="another process owns"):
            with second.exclusive_recovery_lock():
                pytest.fail("second store unexpectedly acquired recovery lock")

    with second.exclusive_recovery_lock():
        assert second.integrity_check()["ok"] is True


def test_backup_and_restore_reject_symbolic_link_destinations(tmp_path) -> None:
    store = KernelStore(tmp_path / "live-symlink.sqlite3")
    backup = tmp_path / "verified-backup.sqlite3"
    store.save_module("core", "1.0.0", "registered", ())
    store.backup_to(backup)

    backup_target = tmp_path / "backup-target.sqlite3"
    backup_link = tmp_path / "backup-link.sqlite3"
    restore_target = tmp_path / "restore-target.sqlite3"
    restore_link = tmp_path / "restore-link.sqlite3"
    try:
        backup_link.symlink_to(backup_target)
        restore_link.symlink_to(restore_target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")

    with pytest.raises(ValueError, match="symbolic link"):
        store.backup_to(backup_link)
    with pytest.raises(ValueError, match="symbolic link"):
        KernelStore.restore_from_backup(backup, restore_link)

    assert not backup_target.exists()
    assert not restore_target.exists()



def test_backup_restore_round_trip_preserves_kernel_data_and_audit(tmp_path) -> None:
    database = tmp_path / "live-round-trip.sqlite3"
    backup = tmp_path / "round-trip-backup.sqlite3"
    restored_path = tmp_path / "restored-round-trip.sqlite3"
    store = KernelStore(database)
    store.save_module("round-trip-core", "1.0.0", "registered", ())
    store.save_grant("round-trip-core", "storage.read")

    backup_result = store.backup_to(backup)
    restore_result = KernelStore.restore_from_backup(backup, restored_path)
    restored = KernelStore(restored_path)

    assert backup_result["ok"] is True
    assert restore_result["ok"] is True
    assert restored.list_modules()[0]["module_id"] == "round-trip-core"
    assert restored.list_grants() == [("round-trip-core", "storage.read")]
    assert restored.audit_integrity()["ok"] is True
    assert restored.integrity_check()["ok"] is True


def test_restore_rejects_corrupt_backup_without_creating_destination(tmp_path) -> None:
    backup = tmp_path / "corrupt-backup.sqlite3"
    destination = tmp_path / "must-not-exist.sqlite3"
    backup.write_bytes(b"not a sqlite database")

    with pytest.raises(sqlite3.DatabaseError):
        KernelStore.restore_from_backup(backup, destination)

    assert not destination.exists()



def test_restore_rejects_symbolic_link_backup_source(tmp_path) -> None:
    store = KernelStore(tmp_path / "source-link-live.sqlite3")
    backup = tmp_path / "source-link-backup.sqlite3"
    linked_backup = tmp_path / "linked-backup.sqlite3"
    destination = tmp_path / "restored-from-link.sqlite3"
    store.save_module("source-link-core", "1.0.0", "registered", ())
    store.backup_to(backup)
    try:
        linked_backup.symlink_to(backup)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")

    with pytest.raises(ValueError, match="backup source.*symbolic link"):
        KernelStore.restore_from_backup(linked_backup, destination)

    assert not destination.exists()


def test_backup_and_restore_refuse_existing_destinations(tmp_path) -> None:
    database = tmp_path / "existing-destination-live.sqlite3"
    store = KernelStore(database)
    backup = tmp_path / "existing-destination-backup.sqlite3"
    backup.write_bytes(b"preserve-existing-backup")
    with pytest.raises(FileExistsError):
        store.backup_to(backup)
    assert backup.read_bytes() == b"preserve-existing-backup"

    valid_backup = tmp_path / "existing-destination-valid.sqlite3"
    store.backup_to(valid_backup)
    destination = tmp_path / "existing-restore-target.sqlite3"
    destination.write_bytes(b"preserve-existing-target")
    with pytest.raises(FileExistsError):
        KernelStore.restore_from_backup(valid_backup, destination)
    assert destination.read_bytes() == b"preserve-existing-target"


def test_independent_installations_keep_configuration_and_audit_separate(tmp_path) -> None:
    first_database = tmp_path / "customer-a" / "kernel.sqlite3"
    second_database = tmp_path / "customer-b" / "kernel.sqlite3"
    first_database.parent.mkdir()
    second_database.parent.mkdir()
    first = KernelStore(first_database)
    second = KernelStore(second_database)

    first.save_config_with_event(
        "control_center.installation",
        {"name": "Customer A", "environment": "production"},
        "2026-12-24T09:00:00+00:00",
        event_id="installation-a-profile",
        event_name="kernel.admin.config.updated",
        payload={"key": "control_center.installation"},
        occurred_at="2026-12-24T09:00:00+00:00",
        actor_id="operator-a",
    )
    second.save_config_with_event(
        "control_center.installation",
        {"name": "Customer B", "environment": "staging"},
        "2026-12-24T09:01:00+00:00",
        event_id="installation-b-profile",
        event_name="kernel.admin.config.updated",
        payload={"key": "control_center.installation"},
        occurred_at="2026-12-24T09:01:00+00:00",
        actor_id="operator-b",
    )

    first.close()
    second.close()
    first = KernelStore(first_database)
    second = KernelStore(second_database)

    assert first.get_config("control_center.installation") == {
        "key": "control_center.installation",
        "value": {"environment": "production", "name": "Customer A"},
        "updated_at": "2026-12-24T09:00:00+00:00",
    }
    assert second.get_config("control_center.installation") == {
        "key": "control_center.installation",
        "value": {"environment": "staging", "name": "Customer B"},
        "updated_at": "2026-12-24T09:01:00+00:00",
    }
    assert first.list_audit(10)[0]["actor_id"] == "operator-a"
    assert second.list_audit(10)[0]["actor_id"] == "operator-b"
    assert first.audit_integrity()["ok"] is True
    assert second.audit_integrity()["ok"] is True



def test_kernel_store_records_schema_version_atomically(tmp_path):
    database = tmp_path / "schema-version.sqlite3"
    store = KernelStore(database)

    report = store.integrity_check()
    assert report["ok"] is True
    assert report["schema_version"] == KernelStore.SCHEMA_VERSION


def test_kernel_store_refuses_newer_schema_without_modifying_database(tmp_path):
    import sqlite3

    database = tmp_path / "future-schema.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA user_version = 999")
    connection.execute("CREATE TABLE preserve_me (value TEXT NOT NULL)")
    connection.execute("INSERT INTO preserve_me(value) VALUES ('keep')")
    connection.commit()
    connection.close()

    with pytest.raises(RuntimeError, match="newer than supported"):
        KernelStore(database)

    connection = sqlite3.connect(database)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 999
    assert connection.execute("SELECT value FROM preserve_me").fetchone()[0] == "keep"
    connection.close()


def test_kernel_store_creates_verified_backup_before_schema_upgrade(tmp_path, monkeypatch):
    database = tmp_path / "upgrade.sqlite3"
    original = KernelStore(database)
    original.save_module("upgrade-preserve", "1.0.0", "registered", ())
    original.close()
    monkeypatch.setattr(KernelStore, "SCHEMA_VERSION", 3)

    upgraded = KernelStore(database)
    report = upgraded.integrity_check()
    backup_path = report["last_migration_backup"]
    assert report["schema_version"] == 3
    assert backup_path
    assert Path(backup_path).is_file()
    assert Path(backup_path).stat().st_mode & 0o077 == 0
    assert upgraded.list_modules()[0]["module_id"] == "upgrade-preserve"

    backup = sqlite3.connect(backup_path)
    assert backup.execute("PRAGMA user_version").fetchone()[0] == 2
    assert backup.execute(
        "SELECT module_id FROM kernel_modules WHERE module_id='upgrade-preserve'"
    ).fetchone()[0] == "upgrade-preserve"
    assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    backup.close()
    upgraded.close()


def test_failed_schema_upgrade_rolls_back_and_keeps_pre_migration_backup(tmp_path, monkeypatch):
    database = tmp_path / "failed-upgrade.sqlite3"
    original = KernelStore(database)
    original.save_module("rollback-preserve", "1.0.0", "registered", ())
    original.close()
    monkeypatch.setattr(KernelStore, "SCHEMA_VERSION", 3)

    def fail_during_migration(self):
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._create_migration_backup(1)
            connection.execute("CREATE TABLE migration_must_rollback (value TEXT)")
            raise RuntimeError("simulated migration failure")

    monkeypatch.setattr(KernelStore, "_initialize", fail_during_migration)
    with pytest.raises(RuntimeError, match="simulated migration failure"):
        KernelStore(database)

    connection = sqlite3.connect(database)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    assert connection.execute(
        "SELECT module_id FROM kernel_modules WHERE module_id='rollback-preserve'"
    ).fetchone()[0] == "rollback-preserve"
    assert connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='migration_must_rollback'"
    ).fetchone() is None
    connection.close()

    backups = list(tmp_path.glob("failed-upgrade.sqlite3.pre-migration-v1-to-v2-*.sqlite3"))
    assert len(backups) == 1
    backup = sqlite3.connect(backups[0])
    assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    backup.close()


def test_kernel_store_refuses_migration_when_backup_creation_fails(tmp_path, monkeypatch):
    database = tmp_path / "backup-failure.sqlite3"
    original = KernelStore(database)
    original.save_module("must-remain", "1.0.0", "registered", ())
    original.close()
    monkeypatch.setattr(KernelStore, "SCHEMA_VERSION", 3)

    def fail_backup(self, schema_version):
        raise OSError("simulated backup storage failure")

    monkeypatch.setattr(KernelStore, "_create_migration_backup", fail_backup)
    with pytest.raises(OSError, match="simulated backup storage failure"):
        KernelStore(database)

    connection = sqlite3.connect(database)
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    assert connection.execute(
        "SELECT module_id FROM kernel_modules WHERE module_id='must-remain'"
    ).fetchone()[0] == "must-remain"
    connection.close()
    assert not list(tmp_path.glob("backup-failure.sqlite3.pre-migration-*.sqlite3"))


def test_kernel_store_v1_module_schema_adds_legacy_wildcard_compatibility(tmp_path):
    database = tmp_path / "legacy-module-schema.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE kernel_modules (
            module_id TEXT PRIMARY KEY,
            version TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('registered', 'enabled', 'disabled')),
            dependencies TEXT NOT NULL DEFAULT '[]',
            dependency_constraints TEXT NOT NULL DEFAULT '{}'
        )"""
    )
    connection.execute(
        "INSERT INTO kernel_modules(module_id,version,state) VALUES ('legacy','1.0.0','registered')"
    )
    connection.execute("PRAGMA user_version = 1")
    connection.commit()
    connection.close()

    store = KernelStore(database)
    record = store.list_modules()[0]
    assert record["module_id"] == "legacy"
    assert record["kernel_api_constraint"] == "*"
    assert store.integrity_check()["schema_version"] == 2
    assert store.integrity_check()["last_migration_backup"]

    migrated = sqlite3.connect(database)
    columns = {row[1] for row in migrated.execute("PRAGMA table_info(kernel_modules)")}
    assert "kernel_api_constraint" in columns
    assert migrated.execute("PRAGMA user_version").fetchone()[0] == 2
    migrated.close()


def test_in_memory_store_serializes_concurrent_transactions() -> None:
    from concurrent.futures import ThreadPoolExecutor

    store = KernelStore(":memory:")

    def save(index: int) -> None:
        store.save_module(f"module-{index}", "1.0.0", "registered", ())

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(save, range(32)))

    modules = store.list_modules()
    assert len(modules) == 32
    assert {module["module_id"] for module in modules} == {
        f"module-{index}" for index in range(32)
    }
    store.close()
