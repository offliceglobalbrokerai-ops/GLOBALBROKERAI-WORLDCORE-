"""Consistent, hash-verified SQLite backup and atomic restore primitives."""
from __future__ import annotations

import hashlib
import json
from contextlib import closing
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any


class BackupError(Exception):
    """Base error for database backup and restore."""


class BackupIntegrityError(BackupError):
    """Backup bytes or SQLite integrity checks do not match the manifest."""


def _digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _check_sqlite(path: Path) -> None:
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
            rows = tuple(str(row[0]) for row in connection.execute("PRAGMA integrity_check"))
            violations = tuple(connection.execute("PRAGMA foreign_key_check"))
    except sqlite3.DatabaseError as exc:
        raise BackupIntegrityError("SQLite backup cannot be opened or checked") from exc
    if rows != ("ok",) or violations:
        raise BackupIntegrityError("SQLite backup failed integrity or foreign-key checks")


class SQLiteBackupManager:
    """Back up one SQLite database; external object files require a separate backup."""

    def create(self, database_path: str | Path, backup_path: str | Path) -> dict[str, Any]:
        source_input = Path(database_path).expanduser().absolute()
        if source_input.is_symlink() or not source_input.is_file():
            raise FileNotFoundError("Source database must be an existing regular file")
        source = source_input.resolve()
        target = Path(backup_path).expanduser().absolute()
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.resolve() == source:
            raise ValueError("Backup destination must differ from source database")
        manifest_path = Path(str(target) + ".manifest.json")
        if target.is_symlink() or manifest_path.is_symlink():
            raise ValueError("Backup destinations must not be symbolic links")
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            with closing(
                sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
            ) as src:
                with closing(sqlite3.connect(temporary)) as dst:
                    src.backup(dst)
                    dst.commit()
            _check_sqlite(temporary)
            digest = _digest(temporary)
            size = temporary.stat().st_size
            os.replace(temporary, target)
            manifest = {
                "format": "worldcore-sqlite-backup-v1",
                "sha256": digest,
                "size_bytes": size,
                "database_name": source.name,
            }
            manifest_tmp = Path(str(manifest_path) + ".tmp")
            manifest_tmp.write_text(
                json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            os.replace(manifest_tmp, manifest_path)
            return manifest
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def verify(self, backup_path: str | Path) -> dict[str, Any]:
        backup = Path(backup_path).expanduser().absolute()
        manifest_path = Path(str(backup) + ".manifest.json")
        if backup.is_symlink() or manifest_path.is_symlink():
            raise BackupIntegrityError("Backup paths must not be symbolic links")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BackupIntegrityError("Backup manifest is missing or invalid") from exc
        if not isinstance(manifest, dict):
            raise BackupIntegrityError("Backup manifest must be a JSON object")
        if manifest.get("format") != "worldcore-sqlite-backup-v1":
            raise BackupIntegrityError("Unsupported backup format")
        if not backup.is_file() or backup.stat().st_size != manifest.get("size_bytes"):
            raise BackupIntegrityError("Backup size does not match manifest")
        if not isinstance(manifest.get("sha256"), str) or _digest(backup) != manifest["sha256"]:
            raise BackupIntegrityError("Backup checksum does not match manifest")
        _check_sqlite(backup)
        return manifest

    def restore(self, backup_path: str | Path, destination_path: str | Path) -> dict[str, Any]:
        backup = Path(backup_path).expanduser().absolute()
        destination = Path(destination_path).expanduser().absolute()
        if backup.resolve() == destination.resolve():
            raise ValueError("Restore destination must differ from backup")
        if destination.is_symlink():
            raise ValueError("Restore destination must not be a symbolic link")
        manifest = self.verify(backup)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.name}.", suffix=".restore", dir=destination.parent
        )
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            with closing(
                sqlite3.connect(backup.resolve().as_uri() + "?mode=ro", uri=True)
            ) as src:
                with closing(sqlite3.connect(temporary)) as dst:
                    src.backup(dst)
                    dst.commit()
            _check_sqlite(temporary)
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return {
            "restored": True,
            "destination": str(destination),
            "sha256": manifest["sha256"],
            "size_bytes": manifest["size_bytes"],
        }
