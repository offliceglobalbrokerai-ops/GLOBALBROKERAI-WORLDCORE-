"""Tenant-scoped local object storage for the Free Core.

The service provides bounded streaming uploads and verified streaming reads.
Object-level permissions, durable exports, encrypted backups and restore are
separate follow-up stages.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import stat
from pathlib import Path
from typing import Any, AsyncIterable, Iterator
from uuid import uuid4


class StorageError(Exception):
    """Base error for storage operations."""


class ObjectNotFound(StorageError):
    """Object is absent or not visible in the requested tenant scope."""


class StorageIntegrityError(StorageError):
    """Stored bytes do not match their metadata."""


class StorageLimitExceeded(StorageError):
    """Upload exceeds the configured byte limit."""


class LocalObjectStorage:
    """SQLite metadata plus an opaque-key local filesystem object store."""

    def __init__(
        self,
        database_path: str | Path,
        root: str | Path,
        *,
        max_object_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        if isinstance(max_object_bytes, bool) or not isinstance(max_object_bytes, int):
            raise ValueError("max_object_bytes must be an integer")
        if not 1 <= max_object_bytes <= 1024 * 1024 * 1024:
            raise ValueError("max_object_bytes must be between 1 byte and 1 GiB")
        self.database_path = str(database_path)
        self._database_target = self.database_path
        self._database_uri = False
        self._memory_keeper: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._database_target = (
                f"file:worldcore-storage-{uuid4().hex}?mode=memory&cache=shared"
            )
            self._database_uri = True
            self._memory_keeper = sqlite3.connect(
                self._database_target, uri=True, timeout=10, check_same_thread=False
            )
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.root = Path(root).expanduser().absolute()
        self.max_object_bytes = max_object_bytes
        self._prepare_root()
        self._initialize()

    def _prepare_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        current = Path(self.root.anchor)
        for part in self.root.parts[1:]:
            current = current / part
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise ValueError("Storage root path must contain only real directories")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self._database_target, timeout=10, uri=self._database_uri
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS stored_objects (
                    object_id TEXT PRIMARY KEY,
                    tenant_id TEXT,
                    owner_account_id TEXT NOT NULL,
                    storage_key TEXT NOT NULL UNIQUE,
                    original_filename TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0),
                    sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
                    classification TEXT NOT NULL,
                    schema_version INTEGER NOT NULL,
                    state TEXT NOT NULL CHECK(state IN
                        ('staging', 'active', 'quarantined', 'deleting', 'deleted', 'failed')),
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    deleted_at TEXT
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_stored_objects_scope
                ON stored_objects(tenant_id, created_at, object_id)
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_stored_objects_owner
                ON stored_objects(tenant_id, owner_account_id)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS storage_audit_events (
                    event_id TEXT PRIMARY KEY,
                    tenant_id TEXT,
                    actor_id TEXT NOT NULL,
                    object_id TEXT,
                    action TEXT NOT NULL,
                    result TEXT NOT NULL,
                    occurred_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    correlation_id TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_storage_audit_scope
                ON storage_audit_events(tenant_id, occurred_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS object_permissions (
                    permission_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    object_id TEXT NOT NULL REFERENCES stored_objects(object_id) ON DELETE CASCADE,
                    principal_id TEXT NOT NULL,
                    permission TEXT NOT NULL CHECK(permission IN ('read', 'write', 'delete')),
                    granted_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    UNIQUE(tenant_id, object_id, principal_id, permission)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_object_permissions_principal
                ON object_permissions(tenant_id, principal_id, permission, object_id)
            """)

    @staticmethod
    def _validate_scope(tenant_id: str | None, actor_id: str) -> None:
        if tenant_id is not None and (not isinstance(tenant_id, str) or not tenant_id.strip()):
            raise ValueError("tenant_id must be a non-empty string or None")
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 200:
            raise ValueError("Authenticated actor is required")

    @staticmethod
    def _safe_metadata(filename: str, media_type: str) -> tuple[str, str]:
        if not isinstance(filename, str) or not filename or len(filename) > 255:
            raise ValueError("filename must contain 1 to 255 characters")
        if any(ch in filename for ch in ("/", "\\", "\x00")):
            raise ValueError("filename must be a display name, not a path")
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in filename):
            raise ValueError("filename contains control characters")
        if not isinstance(media_type, str) or len(media_type) > 127:
            raise ValueError("Invalid media type")
        normalized = media_type.strip().lower()
        if not re.fullmatch(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+", normalized):
            raise ValueError("Invalid media type")
        return filename, normalized

    def _object_path(self, storage_key: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{2}/[a-f0-9]{32}", storage_key):
            raise StorageIntegrityError("Invalid internal storage key")
        parent = self.root / storage_key[:2]
        try:
            parent.mkdir(mode=0o700, exist_ok=True)
            parent_info = parent.lstat()
            root_info = self.root.lstat()
        except OSError as exc:
            raise StorageIntegrityError("Storage directory is unavailable") from exc
        if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
            raise StorageIntegrityError("Storage root is not a real directory")
        if stat.S_ISLNK(parent_info.st_mode) or not stat.S_ISDIR(parent_info.st_mode):
            raise StorageIntegrityError("Object directory is not a real directory")
        if parent.parent != self.root:
            raise StorageIntegrityError("Object path escaped storage root")
        return parent / storage_key.split("/", 1)[1]

    def _audit(
        self,
        connection: sqlite3.Connection,
        tenant_id: str | None,
        actor_id: str,
        object_id: str | None,
        action: str,
        result: str,
        correlation_id: str,
    ) -> None:
        connection.execute(
            """INSERT INTO storage_audit_events
               (event_id, tenant_id, actor_id, object_id, action, result, correlation_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (uuid4().hex, tenant_id, actor_id, object_id, action, result, correlation_id),
        )

    @staticmethod
    def _assert_object_permission(
        connection: sqlite3.Connection, row: sqlite3.Row, *,
        tenant_id: str | None, actor_id: str, permission: str,
        actor_role: str = "member",
    ) -> None:
        if tenant_id is None:
            if row["owner_account_id"] == actor_id:
                return
            raise ObjectNotFound("Object not found")
        if actor_role in {"admin", "owner"} or row["owner_account_id"] == actor_id:
            return
        grant = connection.execute(
            """SELECT 1 FROM object_permissions
               WHERE tenant_id=? AND object_id=? AND principal_id=? AND permission=?""",
            (tenant_id, row["object_id"], actor_id, permission),
        ).fetchone()
        if grant is None:
            raise ObjectNotFound("Object not found")

    def grant_permission(
        self, *, tenant_id: str, actor_id: str, object_id: str,
        principal_id: str, permission: str, actor_role: str = "member",
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        self._validate_scope(tenant_id, actor_id)
        if actor_role not in {"admin", "owner"}:
            raise PermissionError("Organization administrator role required")
        if not isinstance(principal_id, str) or not principal_id.strip() or len(principal_id) > 200:
            raise ValueError("principal_id must contain 1 to 200 characters")
        if permission not in {"read", "write", "delete"}:
            raise ValueError("permission must be read, write or delete")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT object_id FROM stored_objects
                   WHERE object_id=? AND tenant_id=? AND state='active'""",
                (object_id, tenant_id),
            ).fetchone()
            if row is None:
                raise ObjectNotFound("Object not found")
            connection.execute(
                """INSERT INTO object_permissions
                   (permission_id, tenant_id, object_id, principal_id, permission, granted_by)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(tenant_id, object_id, principal_id, permission) DO NOTHING""",
                (uuid4().hex, tenant_id, object_id, principal_id.strip(), permission, actor_id),
            )
            self._audit(connection, tenant_id, actor_id, object_id, "permission.granted",
                        "success", correlation_id or uuid4().hex)
        return {"object_id": object_id, "principal_id": principal_id.strip(),
                "permission": permission, "granted": True}

    def revoke_permission(
        self, *, tenant_id: str, actor_id: str, object_id: str,
        principal_id: str, permission: str, actor_role: str = "member",
        correlation_id: str | None = None, actor_role: str = "member",
    ) -> bool:
        self._validate_scope(tenant_id, actor_id)
        if actor_role not in {"admin", "owner"}:
            raise PermissionError("Organization administrator role required")
        if not isinstance(principal_id, str) or not principal_id.strip() or len(principal_id) > 200:
            raise ValueError("principal_id must contain 1 to 200 characters")
        if permission not in {"read", "write", "delete"}:
            raise ValueError("permission must be read, write or delete")
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT object_id FROM stored_objects
                   WHERE object_id=? AND tenant_id=? AND state='active'""",
                (object_id, tenant_id),
            ).fetchone()
            if row is None:
                raise ObjectNotFound("Object not found")
            removed = connection.execute(
                """DELETE FROM object_permissions
                   WHERE tenant_id=? AND object_id=? AND principal_id=? AND permission=?""",
                (tenant_id, object_id, principal_id.strip(), permission),
            ).rowcount
            self._audit(connection, tenant_id, actor_id, object_id, "permission.revoked",
                        "success" if removed else "no_change", correlation_id or uuid4().hex)
        return removed == 1

    def create_object(
        self,
        *,
        tenant_id: str | None,
        owner_account_id: str,
        actor_id: str,
        filename: str,
        media_type: str,
        data: bytes,
        classification: str = "internal",
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        self._validate_scope(tenant_id, actor_id)
        if not isinstance(owner_account_id, str) or not owner_account_id.strip():
            raise ValueError("owner_account_id is required")
        if not isinstance(data, bytes):
            raise TypeError("data must be bytes")
        if len(data) > self.max_object_bytes:
            raise StorageLimitExceeded("Object exceeds configured size limit")
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError("Invalid data classification")
        clean_filename, clean_media_type = self._safe_metadata(filename, media_type)

        object_id = uuid4().hex
        storage_key = f"{object_id[:2]}/{object_id}"
        path = self._object_path(storage_key)
        digest = hashlib.sha256(data).hexdigest()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        flags |= getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
        try:
            with os.fdopen(fd, "wb", closefd=True) as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """INSERT INTO stored_objects
                       (object_id, tenant_id, owner_account_id, storage_key,
                        original_filename, media_type, size_bytes, sha256,
                        classification, schema_version, state)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'active')""",
                    (object_id, tenant_id, owner_account_id, storage_key,
                     clean_filename, clean_media_type, len(data), digest, classification),
                )
                self._audit(
                    connection, tenant_id, actor_id, object_id, "object.created",
                    "success", correlation_id or uuid4().hex,
                )
        except Exception:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return {
            "object_id": object_id,
            "tenant_id": tenant_id,
            "filename": clean_filename,
            "media_type": clean_media_type,
            "size_bytes": len(data),
            "sha256": digest,
            "classification": classification,
            "state": "active",
        }

    async def create_object_stream(
        self,
        *,
        tenant_id: str | None,
        owner_account_id: str,
        actor_id: str,
        filename: str,
        media_type: str,
        chunks: AsyncIterable[bytes],
        classification: str = "internal",
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        """Persist an async byte stream without buffering the complete object."""
        self._validate_scope(tenant_id, actor_id)
        if not isinstance(owner_account_id, str) or not owner_account_id.strip():
            raise ValueError("owner_account_id is required")
        clean_filename, clean_media_type = self._safe_metadata(filename, media_type)
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError("Invalid data classification")

        object_id = uuid4().hex
        storage_key = f"{object_id[:2]}/{object_id}"
        path = self._object_path(storage_key)
        correlation = correlation_id or uuid4().hex
        empty_digest = hashlib.sha256(b"").hexdigest()

        # Commit a non-readable staging row before touching the filesystem.
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT INTO stored_objects
                   (object_id, tenant_id, owner_account_id, storage_key,
                    original_filename, media_type, size_bytes, sha256,
                    classification, schema_version, state)
                   VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, 1, 'staging')""",
                (object_id, tenant_id, owner_account_id, storage_key,
                 clean_filename, clean_media_type, empty_digest, classification),
            )
            self._audit(
                connection, tenant_id, actor_id, object_id, "object.upload_started",
                "success", correlation,
            )

        digest = hashlib.sha256()
        total = 0
        fd: int | None = None
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            flags |= getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(path, flags, 0o600)
            with os.fdopen(fd, "wb", closefd=True) as stream:
                fd = None
                async for chunk in chunks:
                    if not isinstance(chunk, bytes):
                        raise TypeError("Upload stream must yield bytes")
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > self.max_object_bytes:
                        raise StorageLimitExceeded("Object exceeds configured size limit")
                    digest.update(chunk)
                    stream.write(chunk)
                if total == 0:
                    raise ValueError("Empty objects are not accepted")
                stream.flush()
                os.fsync(stream.fileno())

            final_digest = digest.hexdigest()
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                changed = connection.execute(
                    """UPDATE stored_objects SET size_bytes=?, sha256=?, state='active',
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE object_id=? AND tenant_id IS ? AND state='staging'""",
                    (total, final_digest, object_id, tenant_id),
                ).rowcount
                if changed != 1:
                    raise StorageIntegrityError("Upload staging record changed unexpectedly")
                self._audit(
                    connection, tenant_id, actor_id, object_id, "object.upload_completed",
                    "success", correlation,
                )
            return {
                "object_id": object_id,
                "tenant_id": tenant_id,
                "filename": clean_filename,
                "media_type": clean_media_type,
                "size_bytes": total,
                "sha256": final_digest,
                "classification": classification,
                "state": "active",
            }
        except Exception:
            if fd is not None:
                os.close(fd)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """UPDATE stored_objects SET state='failed',
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                       WHERE object_id=? AND state='staging'""",
                    (object_id,),
                )
                self._audit(
                    connection, tenant_id, actor_id, object_id, "object.upload_failed",
                    "failure", correlation,
                )
            raise

    async def replace_object_stream(
        self,
        *,
        tenant_id: str | None,
        actor_id: str,
        object_id: str,
        expected_sha256: str,
        filename: str,
        media_type: str,
        chunks: AsyncIterable[bytes],
        classification: str = "internal",
        correlation_id: str | None = None, actor_role: str = "member",
    ) -> dict[str, Any]:
        """Replace an object using compare-and-swap and an atomic metadata pointer change."""
        self._validate_scope(tenant_id, actor_id)
        if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
            raise ValueError("A valid expected SHA-256 digest is required")
        clean_filename, clean_media_type = self._safe_metadata(filename, media_type)
        if classification not in {"public", "internal", "confidential", "restricted"}:
            raise ValueError("Invalid data classification")

        new_id = uuid4().hex
        new_key = f"{new_id[:2]}/{new_id}"
        new_path = self._object_path(new_key)
        digest = hashlib.sha256()
        total = 0
        fd: int | None = None
        correlation = correlation_id or uuid4().hex
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(new_path, flags, 0o600)
            with os.fdopen(fd, "wb", closefd=True) as stream:
                fd = None
                async for chunk in chunks:
                    if not isinstance(chunk, bytes):
                        raise TypeError("Upload stream must yield bytes")
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > self.max_object_bytes:
                        raise StorageLimitExceeded("Object exceeds configured size limit")
                    digest.update(chunk)
                    stream.write(chunk)
                if total == 0:
                    raise ValueError("Empty objects are not accepted")
                stream.flush()
                os.fsync(stream.fileno())

            new_digest = digest.hexdigest()
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                if tenant_id is None:
                    old = connection.execute(
                        """SELECT storage_key FROM stored_objects
                           WHERE object_id=? AND tenant_id IS NULL AND state='active'
                             AND sha256=?""",
                        (object_id, expected_sha256),
                    ).fetchone()
                else:
                    old = connection.execute(
                        """SELECT storage_key FROM stored_objects
                           WHERE object_id=? AND tenant_id=? AND state='active'
                             AND sha256=?""",
                        (object_id, tenant_id, expected_sha256),
                    ).fetchone()
                if old is None:
                    raise ObjectNotFound("Object not found or version conflict")
                current = connection.execute(
                    "SELECT * FROM stored_objects WHERE object_id=? AND tenant_id IS ?",
                    (object_id, tenant_id),
                ).fetchone()
                self._assert_object_permission(connection, current, tenant_id=tenant_id,
                                               actor_id=actor_id, permission="write",
                                               actor_role=actor_role)
                if tenant_id is None:
                    changed = connection.execute(
                        """UPDATE stored_objects SET storage_key=?, original_filename=?,
                           media_type=?, size_bytes=?, sha256=?, classification=?,
                           schema_version=schema_version+1,
                           updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                           WHERE object_id=? AND tenant_id IS NULL AND state='active' AND sha256=?""",
                        (new_key, clean_filename, clean_media_type, total, new_digest,
                         classification, object_id, expected_sha256),
                    ).rowcount
                else:
                    changed = connection.execute(
                        """UPDATE stored_objects SET storage_key=?, original_filename=?,
                           media_type=?, size_bytes=?, sha256=?, classification=?,
                           schema_version=schema_version+1,
                           updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                           WHERE object_id=? AND tenant_id=? AND state='active' AND sha256=?""",
                        (new_key, clean_filename, clean_media_type, total, new_digest,
                         classification, object_id, tenant_id, expected_sha256),
                    ).rowcount
                if changed != 1:
                    raise ObjectNotFound("Object not found or version conflict")
                self._audit(
                    connection, tenant_id, actor_id, object_id, "object.replaced",
                    "success", correlation,
                )
                old_key = old["storage_key"]

            old_path = self._object_path(old_key)
            try:
                old_path.unlink(missing_ok=True)
            except OSError:
                # The new version is committed; orphan cleanup is a separate recovery task.
                pass
            return {
                "object_id": object_id,
                "tenant_id": tenant_id,
                "filename": clean_filename,
                "media_type": clean_media_type,
                "size_bytes": total,
                "sha256": new_digest,
                "classification": classification,
                "state": "active",
            }
        except Exception:
            if fd is not None:
                os.close(fd)
            try:
                new_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def list_objects(
        self, *, tenant_id: str | None, actor_id: str, limit: int = 100,
        actor_role: str = "member",
    ) -> list[dict[str, Any]]:
        self._validate_scope(tenant_id, actor_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as connection:
            if tenant_id is None:
                rows = connection.execute(
                    """SELECT object_id, tenant_id, owner_account_id, original_filename,
                              media_type, size_bytes, sha256, classification, state, created_at
                       FROM stored_objects WHERE tenant_id IS NULL AND owner_account_id=?
                         AND state='active'
                       ORDER BY created_at DESC, object_id DESC LIMIT ?""",
                    (actor_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT o.object_id, o.tenant_id, o.owner_account_id, o.original_filename,
                              o.media_type, o.size_bytes, o.sha256, o.classification, o.state, o.created_at
                       FROM stored_objects o WHERE o.tenant_id=? AND o.state='active'
                         AND (? IN ('admin','owner') OR o.owner_account_id=? OR EXISTS (
                           SELECT 1 FROM object_permissions p
                           WHERE p.tenant_id=o.tenant_id AND p.object_id=o.object_id
                             AND p.principal_id=? AND p.permission='read'))
                       ORDER BY o.created_at DESC, o.object_id DESC LIMIT ?""",
                    (tenant_id, actor_role, actor_id, actor_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def read_object(
        self, *, tenant_id: str | None, actor_id: str, object_id: str,
        actor_role: str = "member",
    ) -> tuple[dict[str, Any], bytes]:
        self._validate_scope(tenant_id, actor_id)
        with self._connect() as connection:
            if tenant_id is None:
                row = connection.execute(
                    "SELECT * FROM stored_objects WHERE object_id=? AND tenant_id IS NULL AND state='active'",
                    (object_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM stored_objects WHERE object_id=? AND tenant_id=? AND state='active'",
                    (object_id, tenant_id),
                ).fetchone()
        if row is None:
            raise ObjectNotFound("Object not found")
        with self._connect() as connection:
            self._assert_object_permission(connection, row, tenant_id=tenant_id,
                                           actor_id=actor_id, permission="read",
                                           actor_role=actor_role)
        path = self._object_path(row["storage_key"])
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags)
        except OSError as exc:
            raise StorageIntegrityError("Stored object is unavailable or unsafe") from exc
        with os.fdopen(fd, "rb", closefd=True) as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise StorageIntegrityError("Stored object is not a regular file")
            if info.st_size != row["size_bytes"]:
                raise StorageIntegrityError("Stored object size does not match metadata")
            content = stream.read(self.max_object_bytes + 1)
        if len(content) > self.max_object_bytes or hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise StorageIntegrityError("Stored object digest does not match metadata")
        metadata = {
            "object_id": row["object_id"],
            "tenant_id": row["tenant_id"],
            "filename": row["original_filename"],
            "media_type": row["media_type"],
            "size_bytes": row["size_bytes"],
            "sha256": row["sha256"],
            "classification": row["classification"],
            "state": row["state"],
        }
        return metadata, content

    def open_object_stream(
        self, *, tenant_id: str | None, actor_id: str, object_id: str,
        chunk_size: int = 64 * 1024, actor_role: str = "member",
    ) -> tuple[dict[str, Any], Iterator[bytes]]:
        """Open a verified object as a bounded-memory iterator.

        A complete SHA-256 preflight is performed on the same no-follow file
        descriptor before any response bytes are yielded. The descriptor stays
        open for the response lifetime and its identity/metadata are checked
        while streaming to detect replacement or mutation.
        """
        self._validate_scope(tenant_id, actor_id)
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or not 1 <= chunk_size <= 1024 * 1024:
            raise ValueError("chunk_size must be between 1 byte and 1 MiB")
        with self._connect() as connection:
            if tenant_id is None:
                row = connection.execute(
                    """SELECT * FROM stored_objects
                       WHERE object_id=? AND tenant_id IS NULL AND state='active'""",
                    (object_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    """SELECT * FROM stored_objects
                       WHERE object_id=? AND tenant_id=? AND state='active'""",
                    (object_id, tenant_id),
                ).fetchone()
        if row is None:
            raise ObjectNotFound("Object not found")
        with self._connect() as connection:
            self._assert_object_permission(connection, row, tenant_id=tenant_id,
                                           actor_id=actor_id, permission="read",
                                           actor_role=actor_role)

        path = self._object_path(row["storage_key"])
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(path, flags)
        except OSError as exc:
            raise StorageIntegrityError("Stored object is unavailable or unsafe") from exc

        stream = os.fdopen(fd, "rb", closefd=True)
        try:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise StorageIntegrityError("Stored object is not a regular file")
            if before.st_size != row["size_bytes"] or before.st_size > self.max_object_bytes:
                raise StorageIntegrityError("Stored object size does not match metadata")

            digest = hashlib.sha256()
            total = 0
            while True:
                block = stream.read(chunk_size)
                if not block:
                    break
                total += len(block)
                if total > self.max_object_bytes:
                    raise StorageIntegrityError("Stored object exceeds configured size limit")
                digest.update(block)
            after_hash = os.fstat(stream.fileno())
            identity = (before.st_dev, before.st_ino, before.st_size,
                        before.st_mtime_ns, before.st_ctime_ns)
            current_identity = (after_hash.st_dev, after_hash.st_ino, after_hash.st_size,
                                after_hash.st_mtime_ns, after_hash.st_ctime_ns)
            if identity != current_identity or total != row["size_bytes"]:
                raise StorageIntegrityError("Stored object changed during integrity verification")
            if digest.hexdigest() != row["sha256"]:
                raise StorageIntegrityError("Stored object digest does not match metadata")
            stream.seek(0)
        except Exception:
            stream.close()
            raise

        metadata = {
            "object_id": row["object_id"],
            "tenant_id": row["tenant_id"],
            "filename": row["original_filename"],
            "media_type": row["media_type"],
            "size_bytes": row["size_bytes"],
            "sha256": row["sha256"],
            "classification": row["classification"],
            "state": row["state"],
        }

        def generate() -> Iterator[bytes]:
            sent = 0
            try:
                while True:
                    current = os.fstat(stream.fileno())
                    current_identity = (current.st_dev, current.st_ino, current.st_size,
                                        current.st_mtime_ns, current.st_ctime_ns)
                    if current_identity != identity:
                        raise StorageIntegrityError("Stored object changed during download")
                    block = stream.read(chunk_size)
                    if not block:
                        break
                    sent += len(block)
                    if sent > row["size_bytes"]:
                        raise StorageIntegrityError("Stored object grew during download")
                    yield block
                if sent != row["size_bytes"]:
                    raise StorageIntegrityError("Stored object was truncated during download")
                final = os.fstat(stream.fileno())
                final_identity = (final.st_dev, final.st_ino, final.st_size,
                                  final.st_mtime_ns, final.st_ctime_ns)
                if final_identity != identity:
                    raise StorageIntegrityError("Stored object changed during download")
            finally:
                stream.close()

        return metadata, generate()

    def delete_object(
        self, *, tenant_id: str | None, actor_id: str, object_id: str,
        correlation_id: str | None = None, actor_role: str = "member",
    ) -> bool:
        self._validate_scope(tenant_id, actor_id)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if tenant_id is None:
                row = connection.execute(
                    "SELECT storage_key FROM stored_objects WHERE object_id=? AND tenant_id IS NULL AND state='active'",
                    (object_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT storage_key FROM stored_objects WHERE object_id=? AND tenant_id=? AND state='active'",
                    (object_id, tenant_id),
                ).fetchone()
            if row is None:
                raise ObjectNotFound("Object not found")
            object_row = connection.execute(
                "SELECT * FROM stored_objects WHERE object_id=? AND tenant_id IS ?",
                (object_id, tenant_id),
            ).fetchone()
            self._assert_object_permission(connection, object_row, tenant_id=tenant_id,
                                           actor_id=actor_id, permission="delete",
                                           actor_role=actor_role)
            connection.execute(
                """UPDATE stored_objects SET state='deleting',
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE object_id=? AND state='active'""", (object_id,)
            )
            self._audit(
                connection, tenant_id, actor_id, object_id, "object.delete_started",
                "success", correlation_id or uuid4().hex,
            )
        path = self._object_path(row["storage_key"])
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageIntegrityError("Object deletion is pending retry") from exc
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """UPDATE stored_objects SET state='deleted', deleted_at=
                   strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE object_id=? AND state='deleting'""", (object_id,)
            )
            self._audit(
                connection, tenant_id, actor_id, object_id, "object.deleted",
                "success", correlation_id or uuid4().hex,
            )
        return True
