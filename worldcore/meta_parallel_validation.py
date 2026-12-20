"""Structural validation and durable quarantine for META records.

Validation checks data contracts and temporal consistency only. It does not
authenticate sources, establish legal validity, or certify legal completeness.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class MetaValidationError(ValueError):
    """Raised when validation or quarantine storage cannot proceed."""


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise MetaValidationError("value is not finite JSON-compatible data") from exc


def _valid_iso_date(value: Any) -> date | datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("date must be an ISO-8601 string")
    try:
        if "T" in value or "t" in value:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                raise ValueError("datetime must include timezone")
            return parsed
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("date is not valid ISO-8601") from exc


class MetaParallelValidationMatrix:
    REQUIRED_FIELDS = (
        "record_id", "jurisdiction_id", "module_id", "schema_version",
        "source_ref", "payload",
    )
    _ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
    _SCHEMA = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$")

    def __init__(
        self,
        database_path: str | Path = "data/meta_validation_quarantine.db",
        *,
        allowed_jurisdictions: set[str] | None = None,
        allowed_schema_versions: set[str] | None = None,
    ) -> None:
        self.database_path = str(database_path)
        self.allowed_jurisdictions = (
            frozenset(allowed_jurisdictions) if allowed_jurisdictions else None
        )
        self.allowed_schema_versions = (
            frozenset(allowed_schema_versions) if allowed_schema_versions else None
        )
        Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS meta_validation_quarantine (
                    record_id TEXT PRIMARY KEY,
                    record_json TEXT NOT NULL,
                    record_sha256 TEXT NOT NULL,
                    findings_json TEXT NOT NULL,
                    findings_sha256 TEXT NOT NULL,
                    quarantined_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_meta_quarantine_time
                    ON meta_validation_quarantine(quarantined_at);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    def validate(self, record: Any) -> dict[str, Any]:
        findings: list[dict[str, str]] = []
        if not isinstance(record, dict):
            return {
                "valid": False, "record_id": None,
                "findings": [{"code": "RECORD_NOT_OBJECT",
                              "field": "$", "detail": "record must be an object"}],
            }
        for field in self.REQUIRED_FIELDS:
            if field not in record:
                findings.append({"code": "REQUIRED_FIELD_MISSING",
                                 "field": field, "detail": "field is required"})
        record_id = record.get("record_id")
        if not isinstance(record_id, str) or not self._ID.fullmatch(record_id):
            findings.append({"code": "INVALID_RECORD_ID", "field": "record_id",
                             "detail": "identifier format is invalid"})
        jurisdiction = record.get("jurisdiction_id")
        if (not isinstance(jurisdiction, str)
                or not re.fullmatch(r"[A-Z]{2}(?:-[A-Z0-9]{1,6})?", jurisdiction)):
            findings.append({"code": "INVALID_JURISDICTION_ID",
                             "field": "jurisdiction_id",
                             "detail": "expected uppercase country or sub-jurisdiction code"})
        elif (self.allowed_jurisdictions is not None
              and jurisdiction not in self.allowed_jurisdictions):
            findings.append({"code": "JURISDICTION_NOT_IN_ALLOWLIST",
                             "field": "jurisdiction_id",
                             "detail": "jurisdiction is not in configured allowlist"})
        module_id = record.get("module_id")
        if not isinstance(module_id, str) or not self._ID.fullmatch(module_id):
            findings.append({"code": "INVALID_MODULE_ID", "field": "module_id",
                             "detail": "module identifier format is invalid"})
        schema = record.get("schema_version")
        if not isinstance(schema, str) or not self._SCHEMA.fullmatch(schema):
            findings.append({"code": "INVALID_SCHEMA_VERSION",
                             "field": "schema_version",
                             "detail": "expected semantic version"})
        elif (self.allowed_schema_versions is not None
              and schema not in self.allowed_schema_versions):
            findings.append({"code": "SCHEMA_VERSION_NOT_ALLOWED",
                             "field": "schema_version",
                             "detail": "schema version is not in configured allowlist"})
        source_ref = record.get("source_ref")
        if not isinstance(source_ref, str) or not source_ref.strip():
            findings.append({"code": "SOURCE_REFERENCE_MISSING",
                             "field": "source_ref",
                             "detail": "non-empty provenance reference is required"})
        else:
            parsed = urlparse(source_ref.strip())
            if not parsed.scheme:
                findings.append({"code": "SOURCE_REFERENCE_MALFORMED",
                                 "field": "source_ref",
                                 "detail": "source reference must include a URI scheme"})
            elif parsed.scheme.lower() == "https" and not parsed.netloc:
                findings.append({"code": "SOURCE_REFERENCE_MALFORMED",
                                 "field": "source_ref",
                                 "detail": "HTTPS source reference must include a host"})
        payload = record.get("payload")
        if not isinstance(payload, dict):
            findings.append({"code": "PAYLOAD_NOT_OBJECT", "field": "payload",
                             "detail": "payload must be a JSON object"})
        else:
            try:
                _canonical(payload)
            except MetaValidationError:
                findings.append({"code": "PAYLOAD_NOT_FINITE_JSON",
                                 "field": "payload",
                                 "detail": "payload contains unsupported or non-finite values"})
            self._validate_temporal(payload, findings)
            self._validate_relationships(record_id, payload, findings)
        try:
            _canonical(record)
        except MetaValidationError:
            findings.append({"code": "RECORD_NOT_FINITE_JSON", "field": "$",
                             "detail": "record contains unsupported or non-finite values"})
        return {
            "valid": not findings,
            "record_id": record_id if isinstance(record_id, str) else None,
            "findings": findings,
            "validation_scope": "structural_and_metadata_only",
            "source_authenticity_verified": False,
            "legal_validity_verified": False,
        }

    @staticmethod
    def _validate_temporal(payload: dict[str, Any],
                           findings: list[dict[str, str]]) -> None:
        start = end = None
        for field in ("effective_from", "effective_until", "valid_from", "valid_until"):
            if field not in payload or payload[field] is None:
                continue
            try:
                parsed = _valid_iso_date(payload[field])
            except ValueError as exc:
                findings.append({"code": "INVALID_TEMPORAL_VALUE",
                                 "field": f"payload.{field}", "detail": str(exc)})
                continue
            if field in ("effective_from", "valid_from"):
                start = parsed
            else:
                end = parsed
        if start is not None and end is not None:
            try:
                if start >= end:
                    findings.append({"code": "TEMPORAL_INTERVAL_INVALID",
                                     "field": "payload.effective_from/effective_until",
                                     "detail": "start must precede exclusive end"})
            except TypeError:
                findings.append({"code": "TEMPORAL_VALUE_TYPE_MISMATCH",
                                 "field": "payload", "detail": "date and datetime cannot be mixed"})

    @staticmethod
    def _validate_relationships(record_id: Any, payload: dict[str, Any],
                                findings: list[dict[str, str]]) -> None:
        relationships = payload.get("relationships")
        if relationships is None:
            return
        if not isinstance(relationships, list):
            findings.append({"code": "RELATIONSHIPS_NOT_LIST",
                             "field": "payload.relationships",
                             "detail": "relationships must be a list"})
            return
        seen: set[tuple[str, str]] = set()
        for index, relation in enumerate(relationships):
            field = f"payload.relationships[{index}]"
            if not isinstance(relation, dict):
                findings.append({"code": "RELATIONSHIP_NOT_OBJECT",
                                 "field": field, "detail": "relationship must be an object"})
                continue
            target = relation.get("target_record_id")
            kind = relation.get("relation_type")
            if not isinstance(target, str) or not target.strip():
                findings.append({"code": "RELATIONSHIP_TARGET_MISSING",
                                 "field": field, "detail": "target_record_id is required"})
            elif target == record_id:
                findings.append({"code": "SELF_RELATIONSHIP",
                                 "field": field, "detail": "record cannot target itself"})
            if not isinstance(kind, str) or not kind.strip():
                findings.append({"code": "RELATIONSHIP_TYPE_MISSING",
                                 "field": field, "detail": "relation_type is required"})
            elif isinstance(target, str):
                key = (kind, target)
                if key in seen:
                    findings.append({"code": "DUPLICATE_RELATIONSHIP",
                                     "field": field, "detail": "duplicate edge in record"})
                seen.add(key)

    def quarantine(self, record: Any, findings: list[dict[str, str]]) -> dict[str, Any]:
        try:
            record_json = _canonical(record)
            findings_json = _canonical(findings)
        except MetaValidationError as exc:
            raise MetaValidationError(
                "quarantine requires JSON-compatible record and findings"
            ) from exc
        record_id = record.get("record_id") if isinstance(record, dict) else None
        if not isinstance(record_id, str) or not record_id.strip():
            record_id = "invalid-" + hashlib.sha256(
                record_json.encode("utf-8")
            ).hexdigest()
        record_hash = hashlib.sha256(record_json.encode("utf-8")).hexdigest()
        findings_hash = hashlib.sha256(findings_json.encode("utf-8")).hexdigest()
        now = datetime.now().astimezone().isoformat()
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT record_sha256, findings_sha256 FROM meta_validation_quarantine "
                "WHERE record_id=?", (record_id,)
            ).fetchone()
            if existing:
                if (existing["record_sha256"] != record_hash
                        or existing["findings_sha256"] != findings_hash):
                    db.rollback()
                    raise MetaValidationError("QUARANTINE_RECORD_ID_CONFLICT")
                db.commit()
                return {"record_id": record_id, "created": False,
                        "record_sha256": record_hash}
            db.execute(
                """INSERT INTO meta_validation_quarantine(
                    record_id, record_json, record_sha256, findings_json,
                    findings_sha256, quarantined_at
                ) VALUES (?, ?, ?, ?, ?, ?)""",
                (record_id, record_json, record_hash, findings_json,
                 findings_hash, now),
            )
            db.commit()
        return {"record_id": record_id, "created": True,
                "record_sha256": record_hash}

    def quarantine_status(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            total = db.execute(
                "SELECT COUNT(*) FROM meta_validation_quarantine"
            ).fetchone()[0]
        return {"quarantined_records": total}

    def get_quarantined(self, record_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT * FROM meta_validation_quarantine WHERE record_id=?",
                (record_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "record_id": row["record_id"],
            "record": json.loads(row["record_json"]),
            "record_sha256": row["record_sha256"],
            "findings": json.loads(row["findings_json"]),
            "findings_sha256": row["findings_sha256"],
            "quarantined_at": row["quarantined_at"],
        }
