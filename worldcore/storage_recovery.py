"""Auditable consistency scans and non-destructive object-store recovery."""
from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import asdict, dataclass
from typing import Any

from worldcore.storage import LocalObjectStorage, StorageIntegrityError


@dataclass(frozen=True)
class StorageIssue:
    object_id: str | None
    kind: str
    detail: str


@dataclass(frozen=True)
class StorageRecoveryReport:
    checked_objects: int
    healthy_objects: int
    issues: tuple[StorageIssue, ...]
    quarantined_object_ids: tuple[str, ...]
    orphan_storage_keys: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "issues": [asdict(issue) for issue in self.issues],
            "healthy": not self.issues,
        }


def inspect_storage(
    storage: LocalObjectStorage, *, repair: bool = False, max_objects: int = 10000
) -> StorageRecoveryReport:
    """Verify active object bytes and optionally quarantine inconsistent metadata.

    Repair never deletes files or metadata. Unreferenced files are reported as
    orphans for an operator to review separately.
    """
    if isinstance(max_objects, bool) or not isinstance(max_objects, int) or not 1 <= max_objects <= 100000:
        raise ValueError("max_objects must be between 1 and 100000")
    issues: list[StorageIssue] = []
    quarantined: list[str] = []
    checked = 0
    healthy = 0
    with storage._connect() as connection:
        rows = connection.execute(
            """SELECT object_id, tenant_id, storage_key, size_bytes, sha256, state
               FROM stored_objects ORDER BY object_id LIMIT ?""",
            (max_objects + 1,),
        ).fetchall()
    if len(rows) > max_objects:
        raise ValueError("Storage scan exceeds configured max_objects bound")

    referenced: set[str] = set()
    for row in rows:
        key = row["storage_key"]
        referenced.add(key)
        if row["state"] != "active":
            issues.append(StorageIssue(row["object_id"], f"state_{row['state']}",
                                       "Object is not in active state"))
            continue
        checked += 1
        try:
            path = storage._object_path(key)
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise OSError("not a regular file")
                if info.st_size != row["size_bytes"] or info.st_size > storage.max_object_bytes:
                    raise OSError("size mismatch")
                digest = hashlib.sha256()
                total = 0
                for chunk in iter(lambda: stream.read(64 * 1024), b""):
                    total += len(chunk)
                    if total > storage.max_object_bytes:
                        raise OSError("object exceeds configured size limit")
                    digest.update(chunk)
                if total != row["size_bytes"] or digest.hexdigest() != row["sha256"]:
                    raise OSError("digest mismatch")
            healthy += 1
        except (OSError, ValueError, StorageIntegrityError):
            issues.append(StorageIssue(row["object_id"], "object_integrity",
                                       "Object missing, unsafe, oversized or inconsistent"))
            if repair:
                with storage._connect() as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    changed = connection.execute(
                        """UPDATE stored_objects SET state='quarantined',
                           updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                           WHERE object_id=? AND tenant_id IS ? AND state='active'""",
                        (row["object_id"], row["tenant_id"]),
                    ).rowcount
                    if changed:
                        storage._audit(
                            connection, row["tenant_id"], "system:storage-recovery",
                            row["object_id"], "object.quarantined", "integrity_failure",
                            "storage-recovery",
                        )
                        quarantined.append(row["object_id"])

    orphan_keys: list[str] = []
    for directory, subdirs, filenames in os.walk(storage.root, followlinks=False):
        subdirs[:] = [name for name in subdirs
                      if not os.path.islink(os.path.join(directory, name))]
        for filename in filenames:
            full = os.path.join(directory, filename)
            relative = os.path.relpath(full, storage.root).replace(os.sep, "/")
            if relative not in referenced:
                orphan_keys.append(relative)
                issues.append(StorageIssue(None, "orphan_file", relative))
    return StorageRecoveryReport(
        checked_objects=checked,
        healthy_objects=healthy,
        issues=tuple(issues),
        quarantined_object_ids=tuple(quarantined),
        orphan_storage_keys=tuple(sorted(orphan_keys)),
    )
