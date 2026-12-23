import sqlite3

import pytest

from worldcore.migrations import (
    Migration,
    MigrationDriftError,
    MigrationError,
    SQLiteMigrationRunner,
)


def test_migrations_apply_in_order_and_are_idempotent(tmp_path):
    db = tmp_path / "migrations.sqlite3"
    runner = SQLiteMigrationRunner(db)
    migrations = [
        Migration("0002_add_label", "ALTER TABLE records ADD COLUMN label TEXT;"),
        Migration("0001_create_records", "CREATE TABLE records (record_id INTEGER PRIMARY KEY);"),
    ]
    first = runner.apply(migrations)
    assert first["applied_now"] == ["0001_create_records", "0002_add_label"]
    assert runner.apply(migrations)["applied_now"] == []
    status = runner.status(migrations)
    assert status["healthy"] is True
    assert status["pending"] == []
    assert status["current_version"] == "0002_add_label"


def test_applied_migration_checksum_is_immutable(tmp_path):
    runner = SQLiteMigrationRunner(tmp_path / "drift.sqlite3")
    runner.apply([Migration("0001_create_items", "CREATE TABLE items (id INTEGER);")])
    with pytest.raises(MigrationDriftError):
        runner.apply([Migration("0001_create_items", "CREATE TABLE items (id TEXT);")])


def test_unknown_applied_migration_blocks_incomplete_manifest(tmp_path):
    runner = SQLiteMigrationRunner(tmp_path / "unknown.sqlite3")
    runner.apply([Migration("0001_create_items", "CREATE TABLE items (id INTEGER);")])
    with pytest.raises(MigrationError, match="absent from this manifest"):
        runner.apply([])


def test_failed_migration_rolls_back_schema_and_version_record(tmp_path):
    db = tmp_path / "rollback.sqlite3"
    runner = SQLiteMigrationRunner(db)
    with pytest.raises(sqlite3.OperationalError):
        runner.apply([
            Migration(
                "0001_partial_failure",
                "CREATE TABLE should_rollback (id INTEGER);\n"
                "INSERT INTO missing_table VALUES (1);",
            )
        ])
    connection = sqlite3.connect(db)
    exists = connection.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='should_rollback'"
    ).fetchone()[0]
    connection.close()
    assert exists == 0
    assert runner.status([])["applied"] == []


def test_duplicate_or_invalid_migration_ids_are_rejected(tmp_path):
    runner = SQLiteMigrationRunner(tmp_path / "validation.sqlite3")
    with pytest.raises(ValueError):
        runner.apply([
            Migration("0001_create_a", "CREATE TABLE a (id INTEGER);"),
            Migration("0001_create_a", "CREATE TABLE b (id INTEGER);"),
        ])
    with pytest.raises(ValueError):
        Migration("latest", "CREATE TABLE a (id INTEGER);")


def test_sql_splitter_preserves_trigger_body(tmp_path):
    runner = SQLiteMigrationRunner(tmp_path / "trigger.sqlite3")
    migration = Migration(
        "0001_trigger",
        "CREATE TABLE audit (value TEXT);\n"
        "CREATE TABLE source (value TEXT);\n"
        "CREATE TRIGGER source_audit AFTER INSERT ON source BEGIN\n"
        "INSERT INTO audit(value) VALUES (NEW.value);\n"
        "END;",
    )
    runner.apply([migration])
    connection = sqlite3.connect(tmp_path / "trigger.sqlite3")
    connection.execute("INSERT INTO source(value) VALUES ('ok')")
    assert connection.execute("SELECT value FROM audit").fetchone()[0] == "ok"
    connection.close()


def test_migration_runner_rejects_non_persistent_memory_database():
    with pytest.raises(ValueError, match="file-backed"):
        SQLiteMigrationRunner(":memory:")
