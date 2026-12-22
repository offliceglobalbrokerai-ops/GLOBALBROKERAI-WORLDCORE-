"""Regression tests for SQLite kernel schema migration with live child rows."""

import sqlite3

from worldcore.kernel.store import KernelStore


def test_legacy_execution_status_migration_preserves_retry_and_dependency_rows(tmp_path):
    path = tmp_path / "legacy-kernel.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE kernel_executions (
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
            owner_token TEXT,
            heartbeat_at TEXT,
            lease_expires_at TEXT
        );
        INSERT INTO kernel_executions VALUES
            ('parent','tenant-a','module.a','failed','a',NULL,NULL,
             '2026-12-20T00:00:00Z','2026-12-20T00:01:00Z',NULL,NULL,NULL),
            ('retry','tenant-a','module.a','queued','a',NULL,NULL,
             '2026-12-20T00:02:00Z','2026-12-20T00:02:00Z',NULL,NULL,NULL);
        CREATE TABLE kernel_execution_retries (
            parent_execution_id TEXT PRIMARY KEY,
            retry_execution_id TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            FOREIGN KEY(parent_execution_id) REFERENCES kernel_executions(execution_id),
            FOREIGN KEY(retry_execution_id) REFERENCES kernel_executions(execution_id)
        );
        INSERT INTO kernel_execution_retries VALUES
            ('parent','retry','2026-12-20T00:02:00Z');
        CREATE TABLE kernel_execution_dependencies (
            execution_id TEXT NOT NULL,
            depends_on_execution_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(execution_id, depends_on_execution_id),
            CHECK(execution_id <> depends_on_execution_id),
            FOREIGN KEY(execution_id) REFERENCES kernel_executions(execution_id),
            FOREIGN KEY(depends_on_execution_id) REFERENCES kernel_executions(execution_id)
        );
        INSERT INTO kernel_execution_dependencies VALUES
            ('retry','parent','2026-12-20T00:03:00Z');
        """
    )
    connection.commit()
    connection.close()

    store = KernelStore(path)

    with store._connect() as migrated:
        assert migrated.execute(
            "SELECT status FROM kernel_executions WHERE execution_id='parent'"
        ).fetchone()[0] == "failed"
        assert migrated.execute(
            "SELECT status FROM kernel_executions WHERE execution_id='retry'"
        ).fetchone()[0] == "queued"
        assert tuple(migrated.execute(
            "SELECT parent_execution_id,retry_execution_id FROM kernel_execution_retries"
        ).fetchone()) == ("parent", "retry")
        assert tuple(migrated.execute(
            "SELECT execution_id,depends_on_execution_id FROM kernel_execution_dependencies"
        ).fetchone()) == ("retry", "parent")
        assert migrated.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert migrated.execute("PRAGMA foreign_key_check").fetchall() == []
        schema = migrated.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='kernel_executions'"
        ).fetchone()[0]
        assert "'cancelled'" in schema
