import json
import sqlite3

import pytest

from worldcore.database_backup import (
    BackupIntegrityError,
    SQLiteBackupManager,
)
from worldcore.database_integrity import inspect_database


def _database(path):
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
    connection.execute(
        "CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER REFERENCES parent(id))"
    )
    connection.execute("INSERT INTO parent VALUES (1)")
    connection.execute("INSERT INTO child VALUES (1, 1)")
    connection.commit()
    connection.close()


def test_integrity_report_checks_sqlite_and_foreign_keys(tmp_path):
    database = tmp_path / "source.sqlite3"
    _database(database)
    report = inspect_database(database)
    assert report.healthy
    assert report.to_dict()["healthy"] is True


def test_integrity_inspection_rejects_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        inspect_database(tmp_path / "missing.sqlite3")


def test_backup_verifies_and_restores_database(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    _database(source)

    manager = SQLiteBackupManager()
    manifest = manager.create(source, backup)
    assert manager.verify(backup) == manifest
    result = manager.restore(backup, restored)
    assert result["restored"] is True
    assert inspect_database(restored).healthy
    connection = sqlite3.connect(restored)
    assert connection.execute("SELECT count(*) FROM child").fetchone()[0] == 1
    connection.close()


def test_backup_rejects_modified_bytes(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    _database(source)
    manager = SQLiteBackupManager()
    manager.create(source, backup)
    with backup.open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(BackupIntegrityError, match="size|checksum"):
        manager.verify(backup)


def test_restore_does_not_replace_destination_on_invalid_manifest(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "destination.sqlite3"
    _database(source)
    manager = SQLiteBackupManager()
    manager.create(source, backup)
    destination.write_bytes(b"keep-me")
    manifest = json.loads((tmp_path / "backup.sqlite3.manifest.json").read_text())
    manifest["sha256"] = "0" * 64
    (tmp_path / "backup.sqlite3.manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(BackupIntegrityError):
        manager.restore(backup, destination)
    assert destination.read_bytes() == b"keep-me"
