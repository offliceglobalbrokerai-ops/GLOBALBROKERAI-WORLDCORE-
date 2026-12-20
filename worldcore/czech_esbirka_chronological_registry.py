"""Chronological Czech legal-act registry adapter and durable staging.

The e-Sbírka REST manual documents a chronological service with year and
month-based operations. Concrete HTTP routes and deployment-specific filter
serialization are supplied by configuration; this module never guesses them.
It stages official registry metadata only, not legal text or legal conclusions.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Callable
from urllib.parse import urlencode, urlparse


class CzechChronologicalRegistryError(RuntimeError):
    """Raised when chronological registry data cannot be safely processed."""


Transport = Callable[[str, dict[str, str], float], tuple[int, bytes, str]]


@dataclass(frozen=True)
class ChronologicalRegistryPage:
    operation: str
    query: dict[str, str]
    records: tuple[dict[str, Any], ...]
    raw_sha256: str


def _transport(url: str, headers: dict[str, str], timeout: float):
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError

    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise CzechChronologicalRegistryError(
            f"e-Sbírka chronological transport failed: {type(exc).__name__}"
        ) from exc


def _canonical(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise CzechChronologicalRegistryError("response contains non-JSON values") from exc


class CzechESbirkaChronologicalRegistry:
    BASE_URL = "https://api.e-sbirka.gov.cz"
    SOURCE_ID = "CZ-ESBIRKA-REST"
    JURISDICTION_ID = "CZ"

    def __init__(
        self,
        source_registry: Any,
        database_path: str | Path = "data/cz_esbirka_chronology.db",
        *,
        transport: Transport | None = None,
        timeout: float = 30.0,
        max_response_bytes: int = 25 * 1024 * 1024,
        first_year: int = 1918,
    ) -> None:
        if not 0 < timeout <= 120:
            raise ValueError("timeout must be in (0, 120]")
        if not 1024 <= max_response_bytes <= 100 * 1024 * 1024:
            raise ValueError("max_response_bytes must be between 1 KiB and 100 MiB")
        if not isinstance(first_year, int) or not 1800 <= first_year <= 2100:
            raise ValueError("first_year must be between 1800 and 2100")
        self.source_registry = source_registry
        self.database_path = str(database_path)
        self.transport = transport or _transport
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.first_year = first_year
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._memory = sqlite3.connect(":memory:", check_same_thread=False) if self.database_path == ":memory:" else None
        if self._memory is not None:
            self._memory.row_factory = sqlite3.Row
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cz_chronological_items (
                    record_id TEXT PRIMARY KEY,
                    stale_url TEXT NOT NULL UNIQUE,
                    official_identifier TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_year INTEGER NOT NULL,
                    source_month INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cz_chronological_year_month
                    ON cz_chronological_items(source_year, source_month);
                CREATE TABLE IF NOT EXISTS cz_chronological_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    committed_unique INTEGER NOT NULL,
                    first_record_id TEXT NOT NULL,
                    last_record_id TEXT NOT NULL,
                    previous_hash TEXT,
                    checkpoint_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cz_chronological_progress (
                    progress_key TEXT PRIMARY KEY,
                    completed INTEGER NOT NULL,
                    item_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cz_chronological_month_progress (
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    completed INTEGER NOT NULL,
                    item_count INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(year, month)
                );
            """)

    def _connection(self):
        if self._memory is not None:
            return _DBContext(self._memory, close=False)
        return _DBContext(sqlite3.connect(self.database_path, timeout=30), close=True)

    def _approved_source(self) -> None:
        source = self.source_registry.get(self.SOURCE_ID)
        if not source or source.get("jurisdiction_id") != "CZ":
            raise CzechChronologicalRegistryError("approved Czech e-Sbírka source is missing")
        if (source.get("status") != "active"
                or source.get("authority_level") != "official"
                or source.get("access_method") != "api"
                or source.get("authentication_required") is not True
                or source.get("base_url", "").rstrip("/") != self.BASE_URL):
            raise CzechChronologicalRegistryError("e-Sbírka source registry approval is invalid")

    @staticmethod
    def _path(path: str) -> str:
        if not isinstance(path, str) or not path.startswith("/") or len(path) > 500:
            raise CzechChronologicalRegistryError("endpoint must be an absolute path")
        parsed = urlparse(path)
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or ".." in path.split("/"):
            raise CzechChronologicalRegistryError("unsafe configured endpoint path")
        return path

    @staticmethod
    def _api_key(key: str) -> str:
        if not isinstance(key, str) or not key.strip() or len(key) > 4096:
            raise CzechChronologicalRegistryError("runtime e-Sbírka API key is required")
        if any(ord(char) < 33 for char in key):
            raise CzechChronologicalRegistryError("API key contains invalid characters")
        return key.strip()

    def fetch_json(
        self,
        operation: str,
        *,
        endpoint_path: str,
        query: dict[str, str],
        api_key: str,
        list_key: str | None = None,
    ) -> ChronologicalRegistryPage:
        self._approved_source()
        if not isinstance(operation, str) or not operation.strip() or len(operation) > 100:
            raise ValueError("operation must be a non-empty label")
        path = self._path(endpoint_path)
        key = self._api_key(api_key)
        if not isinstance(query, dict) or len(query) > 30:
            raise ValueError("query must be a dictionary with at most 30 fields")
        clean_query: dict[str, str] = {}
        for name, value in query.items():
            if (not isinstance(name, str) or not name or len(name) > 100
                    or not isinstance(value, str) or len(value) > 500):
                raise ValueError("query keys and values must be bounded strings")
            clean_query[name] = value
        url = self.BASE_URL + path
        if clean_query:
            url += "?" + urlencode(clean_query)
        headers = {
            "Accept": "application/json",
            "esel-api-access-key": key,
            "User-Agent": "GLOBALBROKERAI-WORLDCORE/1.0.0",
        }
        try:
            status, raw, content_type = self.transport(url, headers, self.timeout)
        except CzechChronologicalRegistryError:
            raise
        except Exception as exc:
            raise CzechChronologicalRegistryError(
                f"chronological transport adapter failed: {type(exc).__name__}"
            ) from exc
        if status != 200:
            raise CzechChronologicalRegistryError(f"unexpected HTTP status: {status}")
        if not isinstance(raw, bytes) or not raw or len(raw) > self.max_response_bytes:
            raise CzechChronologicalRegistryError("response is empty or too large")
        if "json" not in (content_type or "").lower():
            raise CzechChronologicalRegistryError("response is not JSON")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CzechChronologicalRegistryError("response is not valid UTF-8 JSON") from exc
        if not isinstance(payload, dict):
            raise CzechChronologicalRegistryError("expected a JSON object")
        if list_key is not None and not isinstance(payload.get(list_key), list):
            raise CzechChronologicalRegistryError(f"missing expected array field {list_key!r}")
        records = tuple(payload[list_key]) if list_key is not None else (payload,)
        return ChronologicalRegistryPage(
            operation=operation,
            query=clean_query,
            records=records,
            raw_sha256=hashlib.sha256(raw).hexdigest(),
        )

    def fetch_years(
        self, *, endpoint_path: str, api_key: str, list_key: str = "seznam",
    ) -> ChronologicalRegistryPage:
        return self.fetch_json(
            "vypisRoky",
            endpoint_path=endpoint_path,
            query={},
            api_key=api_key,
            list_key=list_key,
        )

    def fetch_months(
        self,
        year: int,
        *,
        endpoint_path: str,
        api_key: str,
        query_parameter: str,
        list_key: str = "dokumentySbírkyVMesici",
        extra_query: dict[str, str] | None = None,
    ) -> ChronologicalRegistryPage:
        if not isinstance(year, int) or not self.first_year <= year <= 2100:
            raise ValueError("year is outside configured chronological range")
        if not isinstance(query_parameter, str) or not query_parameter:
            raise ValueError("query_parameter must be configured from the API contract")
        query = dict(extra_query or {})
        query[query_parameter] = str(year)
        return self.fetch_json(
            "vypisDokumentySbírkyPoMesicich",
            endpoint_path=endpoint_path,
            query=query,
            api_key=api_key,
            list_key=list_key,
        )

    @staticmethod
    def extract_act_records(value: Any, year: int) -> list[dict[str, Any]]:
        if not isinstance(year, int) or not 1800 <= year <= 2100:
            raise ValueError("year must be between 1800 and 2100")
        found: dict[str, dict[str, Any]] = {}

        def visit(node: Any, month: int | None = None) -> None:
            if isinstance(node, list):
                for child in node:
                    visit(child, month)
                return
            if not isinstance(node, dict):
                return
            local_month = month
            if "mesic" in node:
                try:
                    candidate = int(node["mesic"])
                    local_month = candidate if 1 <= candidate <= 12 else month
                except (TypeError, ValueError):
                    pass
            stale_url = node.get("staleUrl")
            identifier = node.get("kodDokumentuSbirky") or node.get("kodDokumentuSbírky")
            title = node.get("nazev")
            if all(isinstance(item, str) and item.strip()
                   for item in (stale_url, identifier, title)):
                parsed = urlparse(stale_url)
                if (parsed.scheme or parsed.netloc or not stale_url.startswith("/")
                        or ".." in stale_url.split("/") or len(stale_url) > 1000):
                    raise CzechChronologicalRegistryError("unsafe staleUrl in chronological record")
                if local_month is None:
                    date_info = node.get("dokumentySbírkyRejstrikInfo")
                    if isinstance(date_info, list) and date_info and isinstance(date_info[0], dict):
                        date_value = date_info[0].get("datum")
                        if isinstance(date_value, str) and len(date_value) >= 7:
                            try:
                                local_month = int(date_value[5:7])
                            except ValueError:
                                local_month = None
                if local_month is None:
                    raise CzechChronologicalRegistryError(
                        "cannot determine month for chronological record"
                    )
                found[stale_url] = {
                    "stale_url": stale_url,
                    "official_identifier": identifier.strip(),
                    "title": title.strip(),
                    "source_year": year,
                    "source_month": local_month,
                    "payload": node,
                }
            for child in node.values():
                if isinstance(child, (dict, list)):
                    visit(child, local_month)

        visit(value)
        return list(found.values())

    def stage_records(self, records: list[dict[str, Any]]) -> dict[str, int]:
        inserted = unchanged = 0
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for record in records:
                stale = record.get("stale_url")
                year = record.get("source_year")
                month = record.get("source_month")
                if (not isinstance(stale, str) or not isinstance(year, int)
                        or not isinstance(month, int) or not 1 <= month <= 12):
                    raise CzechChronologicalRegistryError("normalized record is invalid")
                payload_json = _canonical(record["payload"])
                payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
                record_id = "CZ:CHRON:" + hashlib.sha256(stale.encode("utf-8")).hexdigest()
                existing = db.execute(
                    "SELECT payload_sha256 FROM cz_chronological_items WHERE record_id=?",
                    (record_id,),
                ).fetchone()
                if existing:
                    if existing["payload_sha256"] != payload_hash:
                        raise CzechChronologicalRegistryError(
                            "same staleUrl returned changed metadata; version review required"
                        )
                    db.execute(
                        "UPDATE cz_chronological_items SET last_seen_at=? WHERE record_id=?",
                        (now, record_id),
                    )
                    unchanged += 1
                    continue
                db.execute("""
                    INSERT INTO cz_chronological_items(
                        record_id, stale_url, official_identifier, title, source_year,
                        source_month, payload_json, payload_sha256, first_seen_at, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    record_id, stale, record["official_identifier"], record["title"],
                    year, month, payload_json, payload_hash, now, now,
                ))
                inserted += 1
            self._checkpoint(db, now)
            db.commit()
        return {"inserted_unique": inserted, "unchanged": unchanged}

    @staticmethod
    def _checkpoint(db: sqlite3.Connection, now: str) -> int:
        total = db.execute("SELECT COUNT(*) FROM cz_chronological_items").fetchone()[0]
        previous_count = db.execute(
            "SELECT MAX(committed_unique) FROM cz_chronological_checkpoints"
        ).fetchone()[0] or 0
        made = 0
        while previous_count + 1000 <= total:
            count = previous_count + 1000
            first = db.execute(
                "SELECT record_id FROM cz_chronological_items ORDER BY rowid LIMIT 1 OFFSET ?",
                (count - 1000,),
            ).fetchone()
            last = db.execute(
                "SELECT record_id FROM cz_chronological_items ORDER BY rowid LIMIT 1 OFFSET ?",
                (count - 1,),
            ).fetchone()
            prior = db.execute(
                "SELECT checkpoint_hash FROM cz_chronological_checkpoints "
                "ORDER BY committed_unique DESC LIMIT 1"
            ).fetchone()
            previous_hash = prior["checkpoint_hash"] if prior else None
            checkpoint_id = f"CZ-CHRON:{count}"
            data = {
                "checkpoint_id": checkpoint_id,
                "committed_unique": count,
                "first_record_id": first["record_id"],
                "last_record_id": last["record_id"],
                "previous_hash": previous_hash,
                "created_at": now,
            }
            digest = hashlib.sha256(_canonical(data).encode("utf-8")).hexdigest()
            db.execute("""
                INSERT INTO cz_chronological_checkpoints(
                    checkpoint_id, committed_unique, first_record_id, last_record_id,
                    previous_hash, checkpoint_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                checkpoint_id, count, first["record_id"], last["record_id"],
                previous_hash, digest, now,
            ))
            previous_count = count
            made += 1
        return made

    def mark_year_progress(self, year: int, *, completed: bool, item_count: int) -> None:
        if not isinstance(year, int) or not self.first_year <= year <= 2100:
            raise ValueError("year outside configured range")
        if not isinstance(item_count, int) or item_count < 0:
            raise ValueError("item_count must be non-negative")
        key = f"year:{year}"
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connection() as db:
            db.execute("""
                INSERT INTO cz_chronological_progress(
                    progress_key, completed, item_count, updated_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(progress_key) DO UPDATE SET
                    completed=excluded.completed,
                    item_count=excluded.item_count,
                    updated_at=excluded.updated_at
            """, (key, int(completed), item_count, now))

    def mark_month_progress(
        self, year: int, month: int, *, completed: bool, item_count: int
    ) -> None:
        if not isinstance(year, int) or not self.first_year <= year <= 2100:
            raise ValueError("year outside configured range")
        if not isinstance(month, int) or not 1 <= month <= 12:
            raise ValueError("month must be between 1 and 12")
        if not isinstance(item_count, int) or item_count < 0:
            raise ValueError("item_count must be non-negative")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connection() as db:
            db.execute("""
                INSERT INTO cz_chronological_month_progress(
                    year, month, completed, item_count, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(year, month) DO UPDATE SET
                    completed=excluded.completed,
                    item_count=excluded.item_count,
                    updated_at=excluded.updated_at
            """, (year, month, int(completed), item_count, now))

    def complete_year_if_all_months_processed(self, year: int) -> bool:
        if not isinstance(year, int) or not self.first_year <= year <= 2100:
            raise ValueError("year outside configured range")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connection() as db:
            rows = db.execute(
                "SELECT month, completed, item_count FROM cz_chronological_month_progress "
                "WHERE year=? ORDER BY month", (year,)
            ).fetchall()
            if len(rows) != 12 or [row["month"] for row in rows] != list(range(1, 13)):
                return False
            if any(not row["completed"] for row in rows):
                return False
            total = sum(row["item_count"] for row in rows)
            db.execute("""
                INSERT INTO cz_chronological_progress(
                    progress_key, completed, item_count, updated_at
                ) VALUES (?, 1, ?, ?)
                ON CONFLICT(progress_key) DO UPDATE SET
                    completed=1, item_count=excluded.item_count,
                    updated_at=excluded.updated_at
            """, (f"year:{year}", total, now))
            return True

    def status(self) -> dict[str, Any]:
        with self._lock, self._connection() as db:
            total = db.execute("SELECT COUNT(*) FROM cz_chronological_items").fetchone()[0]
            checkpoints = db.execute(
                "SELECT COUNT(*) FROM cz_chronological_checkpoints"
            ).fetchone()[0]
            progress = db.execute(
                "SELECT COUNT(*) FROM cz_chronological_progress WHERE completed=1"
            ).fetchone()[0]
            years = db.execute(
                "SELECT MIN(source_year), MAX(source_year) FROM cz_chronological_items"
            ).fetchone()
        return {
            "staged_unique_acts": total,
            "checkpoint_count": checkpoints,
            "completed_years": progress,
            "min_staged_year": years[0],
            "max_staged_year": years[1],
            "legal_text_verified": False,
            "historical_coverage_complete": False,
        }

    def verify_checkpoints(self) -> dict[str, Any]:
        with self._lock, self._connection() as db:
            rows = db.execute(
                "SELECT * FROM cz_chronological_checkpoints ORDER BY committed_unique"
            ).fetchall()
            total = db.execute("SELECT COUNT(*) FROM cz_chronological_items").fetchone()[0]
        previous_hash = None
        findings = []
        for row in rows:
            data = {
                "checkpoint_id": row["checkpoint_id"],
                "committed_unique": row["committed_unique"],
                "first_record_id": row["first_record_id"],
                "last_record_id": row["last_record_id"],
                "previous_hash": row["previous_hash"],
                "created_at": row["created_at"],
            }
            digest = hashlib.sha256(_canonical(data).encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous_hash:
                findings.append("CHAIN_MISMATCH")
            if row["checkpoint_hash"] != digest:
                findings.append("HASH_MISMATCH")
            previous_hash = row["checkpoint_hash"]
        if len(rows) != total // 1000:
            findings.append("COUNT_MISMATCH")
        return {
            "checkpoint_count": len(rows),
            "finding_count": len(findings),
            "findings": findings,
            "integrity_verified": bool(rows) and not findings,
        }


class _DBContext:
    def __init__(self, connection: sqlite3.Connection, *, close: bool) -> None:
        self.connection = connection
        self.close_connection = close

    def __enter__(self):
        self.connection.row_factory = sqlite3.Row
        return self.connection

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.connection.commit()
            else:
                self.connection.rollback()
        finally:
            if self.close_connection:
                self.connection.close()
        return False
