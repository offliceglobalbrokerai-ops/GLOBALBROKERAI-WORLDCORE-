"""SQLite schema migration tests for durable kernel executions."""
import sqlite3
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
           VALUES ('legacy-running','tenant-a','module-a','running',?,'t0','t1')""",
        ("a" * 64,),
    )
    connection.commit()
    connection.close()

    store = KernelStore(database)
    record = store.get_execution("legacy-running")
    assert record is not None
    assert record["status"] == "running"
    assert record["request_hash"] == "a" * 64

    assert store.transition_execution(
        "legacy-running", "running", "cancelled", "t2",
        error_code="SandboxExecutionCancelled",
    )
    assert store.get_execution("legacy-running")["status"] == "cancelled"


def test_new_execution_table_accepts_cancelled_terminal_state(tmp_path):
    store = KernelStore(tmp_path / "fresh-kernel.sqlite3")
    assert store.create_execution(
        "fresh-execution", "tenant-b", "module-b", "b" * 64, "t0"
    )
    assert store.transition_execution(
        "fresh-execution", "queued", "running", "t1"
    )
    assert store.transition_execution(
        "fresh-execution", "running", "cancelled", "t2",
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
           VALUES ('concurrent-record','tenant-c','module-c','queued',?,'t0','t0')""",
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
    assert legacy == 0


def test_execution_store_rejects_incomplete_terminal_records(tmp_path):
    store = KernelStore(tmp_path / "terminal-invariants.sqlite3")
    assert store.create_execution("bad-success", "tenant", "module", "d" * 64, "t0")
    assert store.transition_execution("bad-success", "queued", "running", "t1")

    import pytest

    with pytest.raises(ValueError, match="require a result"):
        store.transition_execution("bad-success", "running", "succeeded", "t2")

    assert store.create_execution("bad-failure", "tenant", "module", "e" * 64, "t0")
    assert store.transition_execution("bad-failure", "queued", "running", "t1")
    with pytest.raises(ValueError, match="require an error_code"):
        store.transition_execution("bad-failure", "running", "failed", "t2")

    assert store.create_execution("bad-payload", "tenant", "module", "f" * 64, "t0")
    assert store.transition_execution("bad-payload", "queued", "running", "t1")
    with pytest.raises(ValueError, match="JSON object"):
        store.transition_execution(
            "bad-payload", "running", "succeeded", "t2", result=["not", "an", "object"]
        )


def test_execution_store_rejects_error_code_on_success(tmp_path):
    store = KernelStore(tmp_path / "success-invariants.sqlite3")
    assert store.create_execution("mixed-terminal", "tenant", "module", "1" * 64, "t0")
    assert store.transition_execution("mixed-terminal", "queued", "running", "t1")
    import pytest
    with pytest.raises(ValueError, match="cannot have an error_code"):
        store.transition_execution(
            "mixed-terminal", "running", "succeeded", "t2",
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

 

def test_execution_relationship_tables_enforce_foreign_keys(tmp_path):
    store = KernelStore(tmp_path / "foreign-keys.sqlite3")
    with store._connect() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        import pytest

        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                """INSERT INTO kernel_execution_dependencies
                   (execution_id, depends_on_execution_id, created_at)
                   VALUES ('missing-child', 'missing-parent', '2026-12-23T00:00:00+00:00')"""
            )
