import sqlite3

import pytest

from worldcore.backup_automation import BackupAutomationError, BackupRestoreAutomation
from worldcore.database_backup import BackupIntegrityError, SQLiteBackupManager


def _db(path, value):
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE IF NOT EXISTS records (value TEXT)")
    connection.execute("INSERT INTO records VALUES (?)", (value,))
    connection.commit()
    connection.close()


def test_automation_creates_verified_backup_and_manifest(tmp_path):
    source = tmp_path / "source.sqlite3"
    _db(source, "first")
    service = BackupRestoreAutomation(tmp_path / "backups")
    result = service.create_verified_backup(source)
    assert result["created"] is True
    assert result["verified"] is True
    assert service.manager.verify(result["backup_path"]) == result["manifest"]


def test_restore_automation_refuses_to_overwrite_existing_file(tmp_path):
    source = tmp_path / "source.sqlite3"
    _db(source, "source")
    service = BackupRestoreAutomation(tmp_path / "backups")
    backup = service.create_verified_backup(source)["backup_path"]
    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"keep")
    with pytest.raises(BackupAutomationError, match="already exists"):
        service.restore_to_new_file(backup, destination)
    assert destination.read_bytes() == b"keep"


def test_restore_automation_verifies_before_creating_destination(tmp_path):
    source = tmp_path / "source.sqlite3"
    _db(source, "source")
    service = BackupRestoreAutomation(tmp_path / "backups")
    backup = service.create_verified_backup(source)["backup_path"]
    destination = tmp_path / "restored.sqlite3"
    result = service.restore_to_new_file(backup, destination)
    assert result["restored"] is True
    assert result["verified_before_restore"] is True
    connection = sqlite3.connect(destination)
    assert connection.execute("SELECT value FROM records").fetchone()[0] == "source"
    connection.close()


def test_rotation_keeps_newest_and_never_deletes_unverified_backup(tmp_path):
    source = tmp_path / "source.sqlite3"
    _db(source, "one")
    service = BackupRestoreAutomation(tmp_path / "backups", retain=2)
    first = service.create_verified_backup(source)["backup_path"]
    _db(source, "two")
    second = service.create_verified_backup(source)["backup_path"]
    _db(source, "three")
    third = service.create_verified_backup(source)["backup_path"]
    assert not __import__("pathlib").Path(first).exists()
    assert __import__("pathlib").Path(second).exists()
    assert __import__("pathlib").Path(third).exists()


def test_rotation_preserves_corrupted_old_backup_for_manual_recovery(tmp_path):
    source = tmp_path / "source.sqlite3"
    _db(source, "one")
    service = BackupRestoreAutomation(tmp_path / "backups", retain=1)
    first = service.create_verified_backup(source)["backup_path"]
    with open(first, "ab") as stream:
        stream.write(b"tamper")
    _db(source, "two")
    service.create_verified_backup(source)
    assert __import__("pathlib").Path(first).exists()
    with pytest.raises(BackupIntegrityError):
        service.manager.verify(first)
