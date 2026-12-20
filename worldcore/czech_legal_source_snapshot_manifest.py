"""Immutable provenance manifests for Czech legal source snapshots.

A manifest binds an archived source object to retrieval, schema, transformation,
review, temporal-version and usage-rights metadata. It records assertions; it does
not authenticate a publisher, grant a licence, or certify legal validity.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import urlparse

from .legal_raw_archive import LegalRawArchive

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")
_USAGE_STATES = {"unknown", "permitted", "restricted", "prohibited"}
_ARTIFACT_KINDS = {
    "raw_source", "official_artifact", "normalized_structure",
    "temporal_version", "amendment_dataset", "case_law_dataset",
    "training_dataset", "evaluation_dataset", "other",
}


class CzechLegalSourceSnapshotManifestError(ValueError):
    """Invalid or inconsistent source snapshot manifest."""


class CzechLegalSourceSnapshotManifest:
    """Append-only, content-addressed provenance manifest registry."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-SOURCE-SNAPSHOT-MANIFEST"
    SCHEMA_VERSION = "1.0.0"

    def __init__(
        self,
        archive: LegalRawArchive,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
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
                CREATE TABLE IF NOT EXISTS czech_legal_source_snapshot_manifests (
                    manifest_id TEXT PRIMARY KEY,
                    schema_id TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    external_document_id TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    retrieved_at TEXT NOT NULL,
                    archive_id TEXT NOT NULL,
                    raw_sha256 TEXT NOT NULL,
                    raw_byte_length INTEGER NOT NULL CHECK(raw_byte_length >= 0),
                    artifact_kind TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    normalized_sha256 TEXT,
                    transformation_schema_id TEXT,
                    transformation_schema_version TEXT,
                    importer_id TEXT,
                    temporal_version_id TEXT,
                    artifact_review_id TEXT,
                    archive_rights_status TEXT NOT NULL,
                    rights_status TEXT NOT NULL,
                    rights_basis TEXT,
                    rights_assessed_by TEXT,
                    rights_assessed_at TEXT,
                    commercial_use_status TEXT NOT NULL,
                    ai_training_use_status TEXT NOT NULL,
                    redistribution_status TEXT NOT NULL,
                    terms_url TEXT,
                    notes TEXT,
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_cz_snapshot_manifest_archive
                ON czech_legal_source_snapshot_manifests(archive_id, recorded_at)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_cz_snapshot_manifest_artifact
                ON czech_legal_source_snapshot_manifests(
                    jurisdiction_id, artifact_kind, artifact_id
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _identifier(value: Any, field: str, limit: int = 2000) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalSourceSnapshotManifestError(f"{field} is required")
        return value.strip()

    @staticmethod
    def _timestamp(value: Any, field: str, *, allow_future: bool = False) -> str:
        if not isinstance(value, str):
            raise CzechLegalSourceSnapshotManifestError(
                f"{field} must be timezone-aware ISO-8601"
            )
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise CzechLegalSourceSnapshotManifestError(
                f"{field} must be timezone-aware ISO-8601"
            ) from exc
        if parsed.tzinfo is None:
            raise CzechLegalSourceSnapshotManifestError(
                f"{field} must include a timezone"
            )
        normalized = parsed.astimezone(timezone.utc)
        if not allow_future and normalized > datetime.now(timezone.utc):
            raise CzechLegalSourceSnapshotManifestError(f"{field} cannot be in the future")
        return normalized.isoformat()

    @staticmethod
    def _url(value: Any, field: str) -> str:
        if not isinstance(value, str) or len(value) > 4000:
            raise CzechLegalSourceSnapshotManifestError(f"{field} must be an HTTPS URL")
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise CzechLegalSourceSnapshotManifestError(f"{field} must be an HTTPS URL")
        return value

    @staticmethod
    def _optional_identifier(value: Any, field: str, limit: int = 500) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise CzechLegalSourceSnapshotManifestError(f"{field} must be a non-empty string")
        return value.strip()

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create(
        self,
        *,
        archive_id: str,
        retrieved_at: str,
        artifact_kind: str,
        artifact_id: str,
        rights_status: str | None = None,
        rights_basis: str | None = None,
        rights_assessed_by: str | None = None,
        rights_assessed_at: str | None = None,
        commercial_use_status: str = "unknown",
        ai_training_use_status: str = "unknown",
        redistribution_status: str = "unknown",
        normalized_sha256: str | None = None,
        transformation_schema_id: str | None = None,
        transformation_schema_version: str | None = None,
        importer_id: str | None = None,
        temporal_version_id: str | None = None,
        artifact_review_id: str | None = None,
        terms_url: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        archive_id = self._identifier(archive_id, "archive_id", 200)
        archived = self.archive.get(archive_id)
        if archived is None:
            raise CzechLegalSourceSnapshotManifestError("archive record does not exist")
        if archived["jurisdiction_id"] != "CZ":
            raise CzechLegalSourceSnapshotManifestError("archive record must belong to CZ")

        payload = self.archive.read_content(archive_id)
        raw_digest = hashlib.sha256(payload).hexdigest()
        if raw_digest != archived["content_sha256"] or len(payload) != archived["byte_length"]:
            raise CzechLegalSourceSnapshotManifestError("archived source bytes failed integrity check")

        retrieved = self._timestamp(retrieved_at, "retrieved_at")
        kind = self._identifier(artifact_kind, "artifact_kind", 100)
        if kind not in _ARTIFACT_KINDS:
            raise CzechLegalSourceSnapshotManifestError("unsupported artifact_kind")
        artifact = self._identifier(artifact_id, "artifact_id", 500)
        status = rights_status or archived["rights_status"]
        if status not in {"unknown", "permitted", "restricted", "prohibited"}:
            raise CzechLegalSourceSnapshotManifestError("unsupported rights_status")
        for field, value in (
            ("commercial_use_status", commercial_use_status),
            ("ai_training_use_status", ai_training_use_status),
            ("redistribution_status", redistribution_status),
        ):
            if value not in _USAGE_STATES:
                raise CzechLegalSourceSnapshotManifestError(f"unsupported {field}")
        if normalized_sha256 is not None and (
            not isinstance(normalized_sha256, str) or not _SHA256.fullmatch(normalized_sha256)
        ):
            raise CzechLegalSourceSnapshotManifestError("normalized_sha256 must be lowercase SHA-256")
        if status != "unknown" and not rights_basis:
            raise CzechLegalSourceSnapshotManifestError(
                "rights_basis is required when rights_status is not unknown"
            )
        usage_assessed = any(value != "unknown" for value in (
            commercial_use_status, ai_training_use_status, redistribution_status
        ))
        if usage_assessed and (
            not rights_basis or rights_assessed_by is None or rights_assessed_at is None
        ):
            raise CzechLegalSourceSnapshotManifestError(
                "non-unknown usage rights require a basis, assessor, and assessment timestamp"
            )
        if rights_basis is not None and (not rights_basis.strip() or len(rights_basis) > 4000):
            raise CzechLegalSourceSnapshotManifestError("rights_basis is invalid")
        if rights_assessed_by is not None:
            rights_assessed_by = self._identifier(rights_assessed_by, "rights_assessed_by", 500)
        if rights_assessed_at is not None:
            rights_assessed_at = self._timestamp(rights_assessed_at, "rights_assessed_at")
        if (rights_assessed_by is None) != (rights_assessed_at is None):
            raise CzechLegalSourceSnapshotManifestError(
                "rights_assessed_by and rights_assessed_at must be supplied together"
            )
        if terms_url is not None:
            terms_url = self._url(terms_url, "terms_url")
        optional_fields = {
            "transformation_schema_id": transformation_schema_id,
            "transformation_schema_version": transformation_schema_version,
            "importer_id": importer_id,
            "temporal_version_id": temporal_version_id,
            "artifact_review_id": artifact_review_id,
        }
        optional_fields = {
            key: self._optional_identifier(value, key, 500)
            for key, value in optional_fields.items()
        }
        if notes is not None and (not isinstance(notes, str) or len(notes) > 4000):
            raise CzechLegalSourceSnapshotManifestError("notes is too long")

        fields = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "jurisdiction_id": "CZ",
            "source_id": archived["source_id"],
            "external_document_id": archived["external_document_id"],
            "source_url": archived["source_url"],
            "retrieved_at": retrieved,
            "archive_id": archive_id,
            "raw_sha256": raw_digest,
            "raw_byte_length": len(payload),
            "artifact_kind": kind,
            "artifact_id": artifact,
            "normalized_sha256": normalized_sha256,
            **optional_fields,
            "archive_rights_status": archived["rights_status"],
            "rights_status": status,
            "rights_basis": rights_basis,
            "rights_assessed_by": rights_assessed_by,
            "rights_assessed_at": rights_assessed_at,
            "commercial_use_status": commercial_use_status,
            "ai_training_use_status": ai_training_use_status,
            "redistribution_status": redistribution_status,
            "terms_url": terms_url,
            "notes": notes,
        }
        canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        manifest_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        values = {**fields, "manifest_id": manifest_id, "recorded_at": now}

        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM czech_legal_source_snapshot_manifests WHERE manifest_id=?",
                (manifest_id,),
            ).fetchone()
            if existing is not None:
                db.commit()
                return self._decode(existing) or {}
            db.execute("""
                INSERT INTO czech_legal_source_snapshot_manifests (
                    manifest_id, schema_id, schema_version, jurisdiction_id, source_id,
                    external_document_id, source_url, retrieved_at, archive_id, raw_sha256,
                    raw_byte_length, artifact_kind, artifact_id, normalized_sha256,
                    transformation_schema_id, transformation_schema_version, importer_id,
                    temporal_version_id, artifact_review_id, archive_rights_status,
                    rights_status, rights_basis, rights_assessed_by, rights_assessed_at,
                    commercial_use_status,
                    ai_training_use_status, redistribution_status, terms_url, notes, recorded_at
                ) VALUES (
                    :manifest_id, :schema_id, :schema_version, :jurisdiction_id, :source_id,
                    :external_document_id, :source_url, :retrieved_at, :archive_id, :raw_sha256,
                    :raw_byte_length, :artifact_kind, :artifact_id, :normalized_sha256,
                    :transformation_schema_id, :transformation_schema_version, :importer_id,
                    :temporal_version_id, :artifact_review_id, :archive_rights_status,
                    :rights_status, :rights_basis, :rights_assessed_by, :rights_assessed_at,
                    :commercial_use_status,
                    :ai_training_use_status, :redistribution_status, :terms_url, :notes, :recorded_at
                )
            """, values)
            row = db.execute(
                "SELECT * FROM czech_legal_source_snapshot_manifests WHERE manifest_id=?",
                (manifest_id,),
            ).fetchone()
            db.commit()
        return self._decode(row) or {}

    def get(self, manifest_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM czech_legal_source_snapshot_manifests WHERE manifest_id=?",
                (manifest_id,),
            ).fetchone()
        return self._decode(row)

    def list_manifests(
        self,
        *,
        archive_id: str | None = None,
        artifact_kind: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset non-negative")
        clauses: list[str] = []
        params: list[Any] = []
        if archive_id is not None:
            clauses.append("archive_id=?")
            params.append(self._identifier(archive_id, "archive_id", 200))
        if artifact_kind is not None:
            if artifact_kind not in _ARTIFACT_KINDS:
                raise ValueError("unsupported artifact_kind")
            clauses.append("artifact_kind=?")
            params.append(artifact_kind)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.extend((limit, offset))
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM czech_legal_source_snapshot_manifests" + where
                + " ORDER BY recorded_at, manifest_id LIMIT ? OFFSET ?",
                params,
            ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def verify(self, manifest_id: str) -> dict[str, Any]:
        manifest = self.get(manifest_id)
        if manifest is None:
            raise KeyError(manifest_id)
        archived = self.archive.get(manifest["archive_id"])
        if archived is None:
            return {"manifest_id": manifest_id, "status": "archive_missing",
                    "raw_bytes_verified": False, "manifest_integrity_verified": False}
        try:
            payload = self.archive.read_content(manifest["archive_id"])
        except (OSError, KeyError):
            return {"manifest_id": manifest_id, "status": "archive_bytes_invalid",
                    "raw_bytes_verified": False, "manifest_integrity_verified": False}
        digest = hashlib.sha256(payload).hexdigest()
        raw_ok = (
            digest == manifest["raw_sha256"] == archived["content_sha256"]
            and len(payload) == manifest["raw_byte_length"] == archived["byte_length"]
            and archived["source_id"] == manifest["source_id"]
            and archived["external_document_id"] == manifest["external_document_id"]
            and archived["source_url"] == manifest["source_url"]
            and archived["jurisdiction_id"] == manifest["jurisdiction_id"]
        )
        fields = {key: manifest[key] for key in (
            "schema_id", "schema_version", "jurisdiction_id", "source_id",
            "external_document_id", "source_url", "retrieved_at", "archive_id",
            "raw_sha256", "raw_byte_length", "artifact_kind", "artifact_id",
            "normalized_sha256", "transformation_schema_id",
            "transformation_schema_version", "importer_id", "temporal_version_id",
            "artifact_review_id", "archive_rights_status", "rights_status", "rights_basis", "rights_assessed_by",
            "rights_assessed_at", "commercial_use_status", "ai_training_use_status",
            "redistribution_status", "terms_url", "notes",
        )}
        canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        expected_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        manifest_ok = expected_id == manifest_id
        return {
            "manifest_id": manifest_id,
            "status": "verified" if raw_ok and manifest_ok else "integrity_mismatch",
            "raw_bytes_verified": raw_ok,
            "manifest_integrity_verified": manifest_ok,
            "rights_granted": False,
            "legal_content_verified": False,
            "legal_validity_verified": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS manifest_count,
                       COUNT(DISTINCT archive_id) AS archived_source_count,
                       COUNT(DISTINCT artifact_id) AS artifact_count
                FROM czech_legal_source_snapshot_manifests
            """).fetchone()
        return {
            "manifest_count": row["manifest_count"],
            "archived_source_count": row["archived_source_count"],
            "artifact_count": row["artifact_count"],
            "source_bytes_verified": False,
            "commercial_rights_certified": False,
            "ai_training_rights_certified": False,
            "legal_database_complete": False,
        }
