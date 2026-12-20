"""Human-reviewed classification of archived Czech e-Sbírka legal artifacts.

Classification is evidence metadata, not a legal opinion. No classification is inferred
from a filename, URL suffix, MIME type, or download route alone.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from .legal_raw_archive import LegalRawArchive

CLASSIFICATIONS = {
    "informative_representation",
    "promulgated_binding_pdf",
    "amendment_document",
    "official_gazette_copy",
    "other",
}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class CzechLegalArtifactVerificationError(ValueError):
    """Raised when an artifact cannot be safely classified."""


@dataclass(frozen=True)
class CzechLegalArtifactReview:
    archive_id: str
    classification: str
    official_identifier: str
    reviewed_by: str
    reviewed_at: str
    evidence_url: str
    evidence_excerpt: str
    reviewer_attested_official_origin: bool


class CzechLegalArtifactVerifier:
    """Append-only register of human-reviewed legal artifact classifications."""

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
                CREATE TABLE IF NOT EXISTS czech_legal_artifact_reviews (
                    review_id TEXT PRIMARY KEY,
                    archive_id TEXT NOT NULL UNIQUE,
                    jurisdiction_id TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    official_identifier TEXT NOT NULL,
                    source_url TEXT NOT NULL,
                    evidence_url TEXT NOT NULL,
                    evidence_excerpt TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    byte_length INTEGER NOT NULL CHECK(byte_length > 0),
                    media_type TEXT NOT NULL,
                    reviewed_by TEXT NOT NULL,
                    reviewed_at TEXT NOT NULL,
                    reviewer_attested_official_origin INTEGER NOT NULL
                        CHECK(reviewer_attested_official_origin IN (0, 1)),
                    legal_content_verified INTEGER NOT NULL DEFAULT 0
                        CHECK(legal_content_verified = 0),
                    legal_validity_verified INTEGER NOT NULL DEFAULT 0
                        CHECK(legal_validity_verified = 0),
                    recorded_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_cz_artifact_classification
                ON czech_legal_artifact_reviews(classification, official_identifier)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _identifier(value: str, field: str) -> str:
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise CzechLegalArtifactVerificationError(
                f"{field} must be a valid identifier (1..200 characters)"
            )
        return value

    @staticmethod
    def _timestamp(value: str) -> str:
        if not isinstance(value, str):
            raise CzechLegalArtifactVerificationError("reviewed_at must be timezone-aware ISO-8601")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise CzechLegalArtifactVerificationError(
                "reviewed_at must be timezone-aware ISO-8601"
            ) from exc
        if parsed.tzinfo is None:
            raise CzechLegalArtifactVerificationError("reviewed_at must include a timezone")
        return parsed.astimezone(timezone.utc).isoformat()

    @staticmethod
    def _official_https_url(value: str, field: str) -> str:
        if not isinstance(value, str) or len(value) > 4000:
            raise CzechLegalArtifactVerificationError(f"{field} must be an official HTTPS URL")
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or host not in {"e-sbirka.gov.cz", "www.e-sbirka.gov.cz", "api.e-sbirka.gov.cz"}
            or parsed.username
            or parsed.password
        ):
            raise CzechLegalArtifactVerificationError(
                f"{field} must use the official e-Sbírka HTTPS domain"
            )
        return value

    def review(self, review: CzechLegalArtifactReview) -> dict[str, Any]:
        archive_id = self._identifier(review.archive_id, "archive_id")
        official_identifier = self._identifier(
            review.official_identifier, "official_identifier"
        )
        reviewer = self._identifier(review.reviewed_by, "reviewed_by")
        if review.classification not in CLASSIFICATIONS:
            raise CzechLegalArtifactVerificationError("unsupported artifact classification")
        if not review.reviewer_attested_official_origin:
            raise CzechLegalArtifactVerificationError(
                "reviewer must explicitly attest that the artifact origin was checked"
            )
        if not isinstance(review.evidence_excerpt, str) or not review.evidence_excerpt.strip():
            raise CzechLegalArtifactVerificationError("evidence_excerpt is required")
        if len(review.evidence_excerpt) > 2000:
            raise CzechLegalArtifactVerificationError("evidence_excerpt is too long")
        reviewed_at = self._timestamp(review.reviewed_at)
        evidence_url = self._official_https_url(review.evidence_url, "evidence_url")

        archived = self.archive.get(archive_id)
        if archived is None:
            raise CzechLegalArtifactVerificationError("archive record does not exist")
        if archived["jurisdiction_id"] != "CZ":
            raise CzechLegalArtifactVerificationError("only Czech jurisdiction artifacts are accepted")
        source_url = self._official_https_url(archived["source_url"], "archived source_url")
        payload = self.archive.read_content(archive_id)
        digest = hashlib.sha256(payload).hexdigest()
        if digest != archived["content_sha256"] or len(payload) != archived["byte_length"]:
            raise CzechLegalArtifactVerificationError("archived bytes failed integrity verification")

        media_type = (archived.get("media_type") or "").split(";", 1)[0].lower()
        if review.classification == "promulgated_binding_pdf":
            if media_type != "application/pdf" or not payload.startswith(b"%PDF-"):
                raise CzechLegalArtifactVerificationError(
                    "promulgated_binding_pdf requires verified PDF bytes and application/pdf metadata"
                )
        if review.classification == "informative_representation":
            notes = (archived.get("notes") or "").lower()
            if "informative_not_binding" not in notes:
                raise CzechLegalArtifactVerificationError(
                    "informative representation must carry explicit downloader provenance"
                )

        fields = {
            "archive_id": archive_id,
            "jurisdiction_id": "CZ",
            "classification": review.classification,
            "official_identifier": official_identifier,
            "source_url": source_url,
            "evidence_url": evidence_url,
            "evidence_excerpt": review.evidence_excerpt.strip(),
            "content_sha256": digest,
            "byte_length": len(payload),
            "media_type": media_type or "application/octet-stream",
            "reviewed_by": reviewer,
            "reviewed_at": reviewed_at,
            "reviewer_attested_official_origin": 1,
        }
        canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        review_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM czech_legal_artifact_reviews WHERE archive_id=?",
                (archive_id,),
            ).fetchone()
            if existing is not None:
                if existing["review_id"] == review_id:
                    db.commit()
                    return self._decode(existing)
                db.rollback()
                raise CzechLegalArtifactVerificationError(
                    "archive already has a different immutable review; create a separately governed superseding workflow"
                )
            db.execute("""
                INSERT INTO czech_legal_artifact_reviews (
                    review_id, archive_id, jurisdiction_id, classification,
                    official_identifier, source_url, evidence_url, evidence_excerpt,
                    content_sha256, byte_length, media_type, reviewed_by, reviewed_at,
                    reviewer_attested_official_origin, recorded_at
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
            """, (
                review_id, archive_id, "CZ", fields["classification"],
                fields["official_identifier"], fields["source_url"], fields["evidence_url"],
                fields["evidence_excerpt"], fields["content_sha256"], fields["byte_length"],
                fields["media_type"], fields["reviewed_by"], fields["reviewed_at"], 1, now,
            ))
            row = db.execute(
                "SELECT * FROM czech_legal_artifact_reviews WHERE review_id=?",
                (review_id,),
            ).fetchone()
            db.commit()
        return self._decode(row)

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["reviewer_attested_official_origin"] = bool(
            result["reviewer_attested_official_origin"]
        )
        result["legal_content_verified"] = False
        result["legal_validity_verified"] = False
        result["classification_status"] = "human_review_recorded_not_legal_certification"
        return result

    def get_review(self, archive_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM czech_legal_artifact_reviews WHERE archive_id=?",
                (archive_id,),
            ).fetchone()
        return self._decode(row) if row else None

    def list_reviews(
        self, *, classification: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset non-negative")
        if classification is not None and classification not in CLASSIFICATIONS:
            raise ValueError("unsupported artifact classification")
        with self._lock, self._connect() as db:
            if classification is None:
                rows = db.execute("""
                    SELECT * FROM czech_legal_artifact_reviews
                    ORDER BY recorded_at, review_id LIMIT ? OFFSET ?
                """, (limit, offset)).fetchall()
            else:
                rows = db.execute("""
                    SELECT * FROM czech_legal_artifact_reviews
                    WHERE classification=? ORDER BY recorded_at, review_id LIMIT ? OFFSET ?
                """, (classification, limit, offset)).fetchall()
        return [self._decode(row) for row in rows]
