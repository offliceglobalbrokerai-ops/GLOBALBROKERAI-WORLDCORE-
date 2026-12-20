"""Versioned registry of official legal information sources.

The registry stores source metadata only. It never stores API credentials, fetches remote
content, or treats a source declaration as proof that its content is legally authoritative.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from urllib.parse import urlparse
from uuid import uuid4

AccessMethod = Literal["api", "open_data", "download", "web", "manual"]
SourceStatus = Literal["unverified", "reviewed", "active", "retired"]
AuthorityLevel = Literal["official", "court", "government", "secondary", "unknown"]
_ACCESS = {"api", "open_data", "download", "web", "manual"}
_STATUS = {"unverified", "reviewed", "active", "retired"}
_AUTHORITY = {"official", "court", "government", "secondary", "unknown"}
_CODE = re.compile(r"^[A-Z]{2}$")


def _date(value: str | None, field: str) -> str | None:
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


@dataclass(frozen=True)
class LegalSource:
    source_id: str
    jurisdiction_id: str
    publisher: str
    base_url: str
    access_method: AccessMethod
    authority_level: AuthorityLevel = "unknown"
    status: SourceStatus = "unverified"
    authentication_required: bool | None = None
    terms_url: str | None = None
    licence_id: str | None = None
    coverage_start: str | None = None
    coverage_end: str | None = None
    update_frequency: str | None = None
    limitations: tuple[str, ...] = ()
    checked_at: str | None = None
    connector_version: str | None = None
    notes: str | None = None


class LegalSourceRegistry:
    """SQLite-backed append-only source metadata registry."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=10)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS legal_sources (
                    record_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version > 0),
                    publisher TEXT NOT NULL,
                    base_url TEXT NOT NULL,
                    access_method TEXT NOT NULL,
                    authority_level TEXT NOT NULL,
                    status TEXT NOT NULL,
                    authentication_required INTEGER,
                    terms_url TEXT,
                    licence_id TEXT,
                    coverage_start TEXT,
                    coverage_end TEXT,
                    update_frequency TEXT,
                    limitations_json TEXT NOT NULL,
                    checked_at TEXT,
                    connector_version TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(source_id, version)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_legal_sources_jurisdiction
                ON legal_sources(jurisdiction_id, source_id, version DESC)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate(source: LegalSource) -> dict[str, Any]:
        values = {
            "source_id": source.source_id.strip(),
            "jurisdiction_id": source.jurisdiction_id.strip(),
            "publisher": source.publisher.strip(),
            "base_url": source.base_url.strip(),
        }
        for field, value in values.items():
            if not value or len(value) > 500:
                raise ValueError(f"{field} must contain 1 to 500 characters")
        parsed = urlparse(values["base_url"])
        if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("base_url must be an HTTPS URL without embedded credentials")
        if source.access_method not in _ACCESS:
            raise ValueError("unsupported access_method")
        if source.authority_level not in _AUTHORITY or source.status not in _STATUS:
            raise ValueError("unsupported authority_level or status")
        if source.authentication_required not in (True, False, None):
            raise ValueError("authentication_required must be boolean or unknown")
        if source.terms_url:
            terms = urlparse(source.terms_url)
            if terms.scheme != "https" or not terms.netloc or terms.username or terms.password:
                raise ValueError("terms_url must be HTTPS without embedded credentials")
        start = _date(source.coverage_start, "coverage_start")
        end = _date(source.coverage_end, "coverage_end")
        checked = _date(source.checked_at, "checked_at")
        if start and end and end <= start:
            raise ValueError("coverage_end must be later than coverage_start")
        if len(source.limitations) > 100 or any(not x.strip() or len(x) > 1000 for x in source.limitations):
            raise ValueError("limitations must contain at most 100 non-empty entries")
        for field in ("licence_id", "update_frequency", "connector_version", "notes"):
            value = getattr(source, field)
            if value is not None and len(value) > 4000:
                raise ValueError(f"{field} is too long")
        return {
            **values,
            "access_method": source.access_method,
            "authority_level": source.authority_level,
            "status": source.status,
            "authentication_required": source.authentication_required,
            "terms_url": source.terms_url,
            "licence_id": source.licence_id,
            "coverage_start": start,
            "coverage_end": end,
            "update_frequency": source.update_frequency,
            "limitations_json": json.dumps(list(source.limitations), ensure_ascii=False),
            "checked_at": checked,
            "connector_version": source.connector_version,
            "notes": source.notes,
        }

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["limitations"] = json.loads(result.pop("limitations_json"))
        if result["authentication_required"] is not None:
            result["authentication_required"] = bool(result["authentication_required"])
        return result

    def register(self, source: LegalSource, *, version: int) -> dict[str, Any]:
        if not isinstance(version, int) or version < 1:
            raise ValueError("version must be a positive integer")
        item = self._validate(source)
        record_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            latest = db.execute(
                "SELECT MAX(version) AS version FROM legal_sources WHERE source_id=?",
                (item["source_id"],),
            ).fetchone()["version"]
            if latest is not None and version <= latest:
                raise ValueError("version must exceed the latest source version")
            db.execute("""
                INSERT INTO legal_sources (
                    record_id, source_id, jurisdiction_id, version, publisher, base_url,
                    access_method, authority_level, status, authentication_required,
                    terms_url, licence_id, coverage_start, coverage_end, update_frequency,
                    limitations_json, checked_at, connector_version, notes, created_at
                ) VALUES (
                    :record_id, :source_id, :jurisdiction_id, :version, :publisher, :base_url,
                    :access_method, :authority_level, :status, :authentication_required,
                    :terms_url, :licence_id, :coverage_start, :coverage_end, :update_frequency,
                    :limitations_json, :checked_at, :connector_version, :notes, :created_at
                )
            """, {**item, "record_id": record_id, "version": version, "created_at": now})
            row = db.execute("SELECT * FROM legal_sources WHERE record_id=?", (record_id,)).fetchone()
        return self._decode(row) or {}

    def get(self, source_id: str, *, version: int | None = None) -> dict[str, Any] | None:
        if version is None:
            query = "SELECT * FROM legal_sources WHERE source_id=? ORDER BY version DESC LIMIT 1"
            args: tuple[Any, ...] = (source_id,)
        else:
            query = "SELECT * FROM legal_sources WHERE source_id=? AND version=?"
            args = (source_id, version)
        with self._lock, self._connect() as db:
            row = db.execute(query, args).fetchone()
        return self._decode(row)

    def list_sources(
        self, *, jurisdiction_id: str | None = None, include_retired: bool = False
    ) -> list[dict[str, Any]]:
        clauses = [
            "s.version=(SELECT MAX(x.version) FROM legal_sources x WHERE x.source_id=s.source_id)"
        ]
        params: list[Any] = []
        if jurisdiction_id:
            clauses.append("s.jurisdiction_id=?")
            params.append(jurisdiction_id)
        if not include_retired:
            clauses.append("s.status != 'retired'")
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT s.* FROM legal_sources s WHERE " + " AND ".join(clauses)
                + " ORDER BY s.jurisdiction_id,s.source_id",
                params,
            ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def registry_status(self) -> dict[str, Any]:
        items = self.list_sources(include_retired=True)
        return {
            "source_count": len(items),
            "jurisdiction_count": len({item["jurisdiction_id"] for item in items}),
            "active_source_count": sum(item["status"] == "active" for item in items),
            "all_sources_verified": False,
        }
