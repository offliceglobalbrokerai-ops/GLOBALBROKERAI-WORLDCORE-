"""Controlled ingestion boundary for caller-supplied legal source documents.

No network fetching is performed. Import requires an existing reviewed/active source record
and an explicit rights review supplied by the caller. A source's official status alone does
not establish permission to copy, store, or redistribute its content.
"""
from __future__ import annotations

import json
import sqlite3
from urllib.parse import urlparse
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from .jurisdiction_sources import LegalSourceRegistry
from .legal_raw_archive import LegalRawArchive, RawLegalDocument


@dataclass(frozen=True)
class IngestAuthorization:
    permission_verified: bool
    rights_basis: str
    verified_by: str
    verified_at: str


@dataclass(frozen=True)
class LegalIngestRequest:
    document: RawLegalDocument
    authorization: IngestAuthorization
    payload: bytes


class LegalDocumentIngest:
    """Validates provenance and rights evidence before archiving source bytes."""

    def __init__(
        self,
        source_registry: LegalSourceRegistry,
        archive: LegalRawArchive,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
        self.source_registry = source_registry
        self.archive = archive
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=30)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_ingest_receipts (
                    ingest_id TEXT PRIMARY KEY,
                    archive_id TEXT NOT NULL UNIQUE,
                    source_id TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    rights_basis TEXT NOT NULL,
                    verified_by TEXT NOT NULL,
                    verified_at TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_ingest_jurisdiction
                ON legal_ingest_receipts(jurisdiction_id, ingested_at)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate_authorization(auth: IngestAuthorization) -> dict[str, str]:
        if auth.permission_verified is not True:
            raise PermissionError("explicit permission verification is required")
        values = {}
        for field in ("rights_basis", "verified_by"):
            value = getattr(auth, field)
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError(f"{field} must contain 1 to 2000 characters")
            values[field] = value.strip()
        if not isinstance(auth.verified_at, str):
            raise ValueError("verified_at must be an ISO-8601 timestamp")
        try:
            parsed = datetime.fromisoformat(auth.verified_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("verified_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None:
            raise ValueError("verified_at must include a timezone")
        verified_at = parsed.astimezone(timezone.utc)
        if verified_at > datetime.now(timezone.utc):
            raise ValueError("verified_at cannot be in the future")
        values["verified_at"] = verified_at.isoformat()
        return values

    def ingest(self, request: LegalIngestRequest) -> dict[str, Any]:
        document = request.document
        authorization = self._validate_authorization(request.authorization)
        source = self.source_registry.get(document.source_id)
        if source is None:
            raise LookupError("source is not registered")
        if source["status"] not in {"reviewed", "active"}:
            raise PermissionError("source must be reviewed or active before ingestion")
        if source["jurisdiction_id"] != document.jurisdiction_id:
            raise ValueError("document jurisdiction does not match registered source")
        registered = urlparse(source["base_url"])
        supplied = urlparse(document.source_url)
        base_path = registered.path.rstrip("/")
        if (
            supplied.scheme != "https"
            or supplied.netloc.lower() != registered.netloc.lower()
            or not (supplied.path == base_path or supplied.path.startswith(base_path + "/"))
            or supplied.username
            or supplied.password
        ):
            raise ValueError("document source URL is outside the registered source base URL")
        if document.rights_status != "permitted":
            raise PermissionError("document rights_status must be explicitly permitted")
        if not isinstance(request.payload, bytes):
            raise TypeError("payload must be bytes")
        archived = self.archive.archive(document, request.payload)
        metadata = {
            "external_document_id": document.external_document_id,
            "source_version": document.source_version,
            "media_type": archived["media_type"],
            "rights_status": document.rights_status,
        }
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM legal_ingest_receipts WHERE archive_id=?",
                (archived["archive_id"],),
            ).fetchone()
            if existing is not None:
                db.commit()
                return self._decode(existing) or {}
            ingest_id = str(uuid4())
            db.execute("""
                INSERT INTO legal_ingest_receipts (
                    ingest_id, archive_id, source_id, jurisdiction_id, content_sha256,
                    rights_basis, verified_by, verified_at, ingested_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ingest_id, archived["archive_id"], document.source_id,
                document.jurisdiction_id, archived["content_sha256"],
                authorization["rights_basis"], authorization["verified_by"],
                authorization["verified_at"], now,
                json.dumps(metadata, ensure_ascii=False, sort_keys=True),
            ))
            row = db.execute(
                "SELECT * FROM legal_ingest_receipts WHERE ingest_id=?", (ingest_id,)
            ).fetchone()
            db.commit()
        return self._decode(row) or {}

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["metadata"] = json.loads(result.pop("metadata_json"))
        return result

    def get_receipt(self, ingest_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM legal_ingest_receipts WHERE ingest_id=?", (ingest_id,)
            ).fetchone()
        return self._decode(row)

    def list_receipts(
        self, *, jurisdiction_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset must be non-negative")
        if jurisdiction_id:
            query = """SELECT * FROM legal_ingest_receipts WHERE jurisdiction_id=?
                       ORDER BY ingested_at, ingest_id LIMIT ? OFFSET ?"""
            args: tuple[Any, ...] = (jurisdiction_id, limit, offset)
        else:
            query = """SELECT * FROM legal_ingest_receipts
                       ORDER BY ingested_at, ingest_id LIMIT ? OFFSET ?"""
            args = (limit, offset)
        with self._lock, self._connect() as db:
            rows = db.execute(query, args).fetchall()
        return [self._decode(row) or {} for row in rows]

    def ingest_status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS receipt_count,
                       COUNT(DISTINCT source_id) AS source_count,
                       COUNT(DISTINCT jurisdiction_id) AS jurisdiction_count
                FROM legal_ingest_receipts
            """).fetchone()
        return {
            "receipt_count": row["receipt_count"],
            "source_count": row["source_count"],
            "jurisdiction_count": row["jurisdiction_count"],
            "legal_content_verified": False,
        }
