"""Verified backup rotation and non-destructive restore orchestration."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4

from worldcore.database_backup import BackupError, SQLiteBackupManager


class BackupAutomationError(BackupError):
    """A backup automation policy could not be completed safely."""


class BackupRestoreAutomation:
    """Create verified timestamped backups, rotate safely and restore to new files.

    This is an explicit callable service. It does not start background threads or
    schedule jobs; deployment scheduling remains an external responsibility.
    """

    def __init__(
        self,
        backup_directory: str | Path,
        *,
        manager: SQLiteBackupManager | None = None,
        retain: int = 7,
    ) -> None:
        if isinstance(retain, bool) or not isinstance(retain, int) or retain < 1:
            raise ValueError("retain must be a positive integer")
        self.directory = Path(backup_directory).expanduser().absolute()
        if self.directory.is_symlink():
            raise ValueError("backup directory must not be a symbolic link")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.manager = manager or SQLiteBackupManager()
        self.retain = retain
        self._lock = RLock()

    def create_verified_backup(self, database_path: str | Path) -> dict[str, object]:
        source = Path(database_path).expanduser().absolute()
        if source.is_symlink() or not source.is_file():
            raise FileNotFoundError("source database must be an existing regular file")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        target = self.directory / f"worldcore-{stamp}-{uuid4().hex[:8]}.sqlite3"
        manifest_path = Path(str(target) + ".manifest.json")
        with self._lock:
            try:
                manifest = self.manager.create(source, target)
                verified = self.manager.verify(target)
                if verified != manifest:
                    raise BackupAutomationError("backup verification result differs from creation manifest")
                removed = self._rotate(exclude=target)
            except Exception:
                # The unique destination belongs to this attempt; clean only its
                # own partial artifacts, never an older backup.
                target.unlink(missing_ok=True)
                manifest_path.unlink(missing_ok=True)
                Path(str(manifest_path) + ".tmp").unlink(missing_ok=True)
                raise
        return {
            "created": True,
            "backup_path": str(target),
            "manifest": manifest,
            "verified": True,
            "removed_backups": removed,
        }

    def _rotate(self, *, exclude: Path) -> list[str]:
        candidates = sorted(
            self.directory.glob("worldcore-*.sqlite3"),
            key=lambda item: item.name,
            reverse=True,
        )
        keep = [path for path in candidates if path != exclude]
        keep = [exclude, *keep[: self.retain - 1]]
        keep_set = set(keep)
        removed: list[str] = []
        # Delete only older files whose manifests and bytes still verify.
        for candidate in candidates:
            if candidate in keep_set:
                continue
            try:
                self.manager.verify(candidate)
            except BackupError:
                continue
            manifest = Path(str(candidate) + ".manifest.json")
            if candidate.is_symlink() or manifest.is_symlink():
                continue
            candidate.unlink()
            manifest.unlink(missing_ok=True)
            removed.append(candidate.name)
        return removed

    def restore_to_new_file(
        self, backup_path: str | Path, destination_path: str | Path
    ) -> dict[str, object]:
        backup = Path(backup_path).expanduser().absolute()
        destination = Path(destination_path).expanduser().absolute()
        with self._lock:
            if destination.exists() or destination.is_symlink():
                raise BackupAutomationError("restore destination already exists; choose a new path")
            if backup.is_symlink():
                raise BackupAutomationError("backup path must not be a symbolic link")
            verified_manifest = self.manager.verify(backup)
            result = self.manager.restore(backup, destination)
            if not result.get("restored"):
                raise BackupAutomationError("restore did not report success")
            return {
                "restored": True,
                "destination": str(destination),
                "verified_before_restore": True,
                "sha256": verified_manifest["sha256"],
                "size_bytes": verified_manifest["size_bytes"],
            }
