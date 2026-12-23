"""Immutable, content-addressed archive for legally obtained source documents.

This module stores bytes supplied by a caller. It performs no network access, does not
bypass source access controls, and does not infer that a document is legally authoritative.
"""
from __future__ import annotations

import hashlib
import mimetypes
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RIGHTS = {"unknown", "permitted", "restricted", "prohibited"}


@dataclass(frozen=True)
class RawLegalDocument:
    jurisdiction_id: str
    source_id: str
    external_document_id: str
    source_url: str
    rights_status: str = "unknown"
    media_type: str | None = None
    language: str | None = None
    published_at: str | None = None
    effective_from: str | None = None
    effective_until: str | None = None
    source_version: str | None = None
    notes: str | None = None


class LegalRawArchive:
    """Local content-addressed storage with append-only provenance metadata."""

    def __init__(
        self,
        storage_root: str | Path = "data/legal_raw",
        database_path: str | Path = "data/worldcore.db",
        *,
        max_document_bytes: int = 50 * 1024 * 1024,
    ) -> None:
        if not isinstance(max_document_bytes, int) or max_document_bytes < 1:
            raise ValueError("max_document_bytes must be a positive integer")
        self.storage_root = Path(storage_root).expanduser().resolve()
        self.database_path = str(database_path)
        self.max_document_bytes = max_document_bytes
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        self.storage_root.mkdir(parents=True, exist_ok=True)
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=30)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            db_path = Path(self.database_path).expanduser()
            db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_raw_documents (
                    archive_id TEXT PRIMARY KEY,
                    jurisdiction_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    external_document_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    byte_length INTEGER NOT NULL CHECK(byte_length >= 0),
                    storage_key TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    language TEXT,
                    rights_status TEXT NOT NULL,
                    published_at TEXT,
                    effective_from TEXT,
                    effective_until TEXT,
                    source_version TEXT,
                    notes TEXT,
                    archived_at TEXT NOT NULL,
                    UNIQUE(jurisdiction_id, source_id, external_document_id, content_sha256)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_raw_jurisdiction
                ON legal_raw_documents(jurisdiction_id, source_id, archived_at)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_raw_hash
                ON legal_raw_documents(content_sha256)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _timestamp(value: str | None, field: str) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{field} must be an ISO-8601 timestamp")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise ValueError(f"{field} must include a timezone")
        return parsed.astimezone(timezone.utc).isoformat()

    @classmethod
    def _validate_metadata(cls, document: RawLegalDocument) -> dict[str, Any]:
        fields = (
            "jurisdiction_id", "source_id", "external_document_id", "source_url"
        )
        result: dict[str, Any] = {}
        for field in fields:
            value = getattr(document, field)
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError(f"{field} must contain 1 to 2000 characters")
            result[field] = value.strip()
        parsed = urlparse(result["source_url"])
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("source_url must be HTTPS without embedded credentials")
        if document.rights_status not in _RIGHTS:
            raise ValueError("unsupported rights_status")
        if document.media_type is not None and (
            "/" not in document.media_type or len(document.media_type) > 255
        ):
            raise ValueError("media_type must be a valid type/subtype label")
        for field in ("language", "source_version"):
            value = getattr(document, field)
            if value is not None and (not value.strip() or len(value) > 200):
                raise ValueError(f"{field} must contain 1 to 200 characters")
        for field in ("notes",):
            value = getattr(document, field)
            if value is not None and len(value) > 4000:
                raise ValueError(f"{field} is too long")
        published = cls._timestamp(document.published_at, "published_at")
        start = cls._timestamp(document.effective_from, "effective_from")
        end = cls._timestamp(document.effective_until, "effective_until")
        if start and end and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        return {
            **result,
            "rights_status": document.rights_status,
            "media_type": document.media_type,
            "language": document.language,
            "published_at": published,
            "effective_from": start,
            "effective_until": end,
            "source_version": document.source_version,
            "notes": document.notes,
        }

    def _object_path(self, digest: str) -> Path:
        if not _SHA256.fullmatch(digest):
            raise ValueError("invalid SHA-256 digest")
        target = self.storage_root / digest[:2] / digest[2:]
        if not target.parent.resolve().is_relative_to(self.storage_root):
            raise ValueError("storage path escapes archive root")
        return target

    def _store_object(self, payload: bytes, digest: str) -> str:
        target = self._object_path(digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise OSError("existing content-addressed object failed integrity verification")
            return target.relative_to(self.storage_root).as_posix()
        fd, temporary_name = tempfile.mkstemp(prefix=".incoming-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            link = getattr(os, "link", None)
            if callable(link):
                try:
                    link(temporary_name, target)
                except FileExistsError:
                    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                        raise OSError("concurrent archive object failed integrity verification")
            else:
                # Some platforms (notably restricted/mobile Python builds) do not
                # expose os.link. Create the final object exclusively so concurrent
                # writers cannot overwrite an existing content-addressed object.
                try:
                    object_fd = os.open(
                        target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                    )
                except FileExistsError:
                    if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                        raise OSError("concurrent archive object failed integrity verification")
                else:
                    try:
                        with os.fdopen(object_fd, "wb") as stream:
                            stream.write(payload)
                            stream.flush()
                            os.fsync(stream.fileno())
                    except Exception:
                        try:
                            target.unlink()
                        except FileNotFoundError:
                            pass
                        raise
            return target.relative_to(self.storage_root).as_posix()
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass

    def archive(self, document: RawLegalDocument, payload: bytes) -> dict[str, Any]:
        """Archive caller-supplied bytes and provenance; identical imports are idempotent."""
        if not isinstance(payload, bytes):
            raise TypeError("payload must be bytes")
        if len(payload) > self.max_document_bytes:
            raise ValueError("document exceeds max_document_bytes")
        metadata = self._validate_metadata(document)
        digest = hashlib.sha256(payload).hexdigest()
        storage_key = self._store_object(payload, digest)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("""
                SELECT * FROM legal_raw_documents
                WHERE jurisdiction_id=? AND source_id=? AND external_document_id=?
                  AND content_sha256=?
            """, (metadata["jurisdiction_id"], metadata["source_id"],
                  metadata["external_document_id"], digest)).fetchone()
            if existing is not None:
                db.commit()
                return self._decode(existing) or {}
            archive_id = str(uuid4())
            archived_at = datetime.now(timezone.utc).isoformat()
            db.execute("""
                INSERT INTO legal_raw_documents (
                    archive_id, jurisdiction_id, source_id, external_document_id, source_url,
                    content_sha256, byte_length, storage_key, media_type, language, rights_status,
                    published_at, effective_from, effective_until, source_version, notes, archived_at
                ) VALUES (
                    :archive_id, :jurisdiction_id, :source_id, :external_document_id, :source_url,
                    :content_sha256, :byte_length, :storage_key, :media_type, :language, :rights_status,
                    :published_at, :effective_from, :effective_until, :source_version, :notes, :archived_at
                )
            """, {
                **metadata, "archive_id": archive_id, "content_sha256": digest,
                "byte_length": len(payload), "storage_key": storage_key, "archived_at": archived_at,
                "media_type": metadata["media_type"] or
                    mimetypes.guess_type(metadata["external_document_id"])[0] or
                    "application/octet-stream",
            })
            row = db.execute(
                "SELECT * FROM legal_raw_documents WHERE archive_id=?", (archive_id,)
            ).fetchone()
            db.commit()
        return self._decode(row) or {}

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def get(self, archive_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM legal_raw_documents WHERE archive_id=?", (archive_id,)
            ).fetchone()
        return self._decode(row)

    def read_content(self, archive_id: str) -> bytes:
        record = self.get(archive_id)
        if record is None:
            raise KeyError(archive_id)
        path = self._object_path(record["content_sha256"])
        payload = path.read_bytes()
        if len(payload) != record["byte_length"]:
            raise OSError("archived object length mismatch")
        if hashlib.sha256(payload).hexdigest() != record["content_sha256"]:
            raise OSError("archived object SHA-256 mismatch")
        return payload

    def list_documents(
        self, *, jurisdiction_id: str | None = None, source_id: str | None = None,
        limit: int = 100, offset: int = 0,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset must be non-negative")
        clauses: list[str] = []
        params: list[Any] = []
        if jurisdiction_id:
            clauses.append("jurisdiction_id=?")
            params.append(jurisdiction_id)
        if source_id:
            clauses.append("source_id=?")
            params.append(source_id)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.extend((limit, offset))
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM legal_raw_documents" + where
                + " ORDER BY archived_at, archive_id LIMIT ? OFFSET ?", params
            ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def archive_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS document_count,
                       COUNT(DISTINCT content_sha256) AS unique_object_count,
                       COALESCE(SUM(byte_length), 0) AS logical_bytes
                FROM legal_raw_documents
            """).fetchone()
        return {
            "document_count": row["document_count"],
            "unique_object_count": row["unique_object_count"],
            "logical_bytes": row["logical_bytes"],
            "content_integrity_verified": False,
        }
