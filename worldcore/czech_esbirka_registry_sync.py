"""Paged, resumable Czech e-Sbírka registry synchronization.

The official API manual documents three registry classes and start/pocet paging.
Because route names and deployment schema can evolve, the concrete registry
route and response-list key are explicit deployment configuration, never guessed.
This module stages metadata only; it does not archive legal texts or certify law.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Callable
from urllib.parse import urlencode, urlparse


class CzechESbirkaRegistrySyncError(RuntimeError):
    """Raised when registry synchronization cannot safely continue."""


@dataclass(frozen=True)
class RegistryPage:
    registry_type: str
    start: int
    requested_count: int
    returned_count: int
    records: tuple[dict[str, Any], ...]
    raw_sha256: str


Transport = Callable[[str, dict[str, str], float], tuple[int, bytes, str]]

_ALLOWED_REGISTRIES = {
    "UCINNE_PRAVNI_AKTY",
    "VYHLASENE_PRAVNI_AKTY",
    "ZRUSENE_PRAVNI_AKTY",
}


def _default_transport(url: str, headers: dict[str, str], timeout: float):
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError

    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), response.headers.get("Content-Type", "")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise CzechESbirkaRegistrySyncError(
            f"e-Sbírka registry transport failed: {type(exc).__name__}"
        ) from exc


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


class CzechESbirkaRegistrySync:
    BASE_URL = "https://api.e-sbirka.gov.cz"
    SOURCE_ID = "CZ-ESBIRKA-REST"
    JURISDICTION_ID = "CZ"
    SCHEMA_VERSION = "1.0.0"

    def __init__(
        self,
        source_registry: Any,
        database_path: str | Path = "data/cz_esbirka_registry.db",
        *,
        transport: Transport | None = None,
        timeout: float = 30.0,
        max_response_bytes: int = 20 * 1024 * 1024,
    ) -> None:
        if not 0 < timeout <= 120:
            raise ValueError("timeout must be in (0, 120]")
        if not 1024 <= max_response_bytes <= 100 * 1024 * 1024:
            raise ValueError("max_response_bytes must be between 1 KiB and 100 MiB")
        self.source_registry = source_registry
        self.database_path = str(database_path)
        self.transport = transport or _default_transport
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._memory_connection = (
            sqlite3.connect(":memory:", timeout=30, check_same_thread=False)
            if self.database_path == ":memory:" else None
        )
        if self._memory_connection is not None:
            self._memory_connection.row_factory = sqlite3.Row
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS cz_esbirka_registry_items (
                    record_id TEXT PRIMARY KEY,
                    registry_type TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    stale_url TEXT NOT NULL,
                    official_identifier TEXT NOT NULL,
                    title TEXT NOT NULL,
                    registry_date TEXT,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    UNIQUE(registry_type, stale_url)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS cz_esbirka_registry_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    registry_type TEXT NOT NULL,
                    committed_unique INTEGER NOT NULL,
                    first_record_id TEXT NOT NULL,
                    last_record_id TEXT NOT NULL,
                    previous_hash TEXT,
                    checkpoint_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS cz_esbirka_registry_runs (
                    run_id TEXT PRIMARY KEY,
                    registry_type TEXT NOT NULL,
                    next_start INTEGER NOT NULL,
                    completed INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

    def _connect(self):
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def _approved_source(self) -> dict[str, Any]:
        source = self.source_registry.get(self.SOURCE_ID)
        if not source or source.get("jurisdiction_id") != "CZ":
            raise CzechESbirkaRegistrySyncError("approved Czech e-Sbírka source is missing")
        if (source.get("status") != "active"
                or source.get("authority_level") != "official"
                or source.get("access_method") != "api"
                or source.get("authentication_required") is not True
                or source.get("base_url", "").rstrip("/") != self.BASE_URL):
            raise CzechESbirkaRegistrySyncError("e-Sbírka source registry approval is invalid")
        return source

    @staticmethod
    def _validate_path(path: str) -> str:
        if not isinstance(path, str) or not path.startswith("/") or len(path) > 500:
            raise CzechESbirkaRegistrySyncError("registry_endpoint_path must be an absolute path")
        parsed = urlparse(path)
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
            raise CzechESbirkaRegistrySyncError("registry endpoint must be a path without query")
        if ".." in path.split("/"):
            raise CzechESbirkaRegistrySyncError("registry endpoint contains traversal")
        return path

    @staticmethod
    def _validate_key(api_key: str) -> str:
        if not isinstance(api_key, str) or not api_key.strip() or len(api_key) > 4096:
            raise CzechESbirkaRegistrySyncError("valid runtime API key is required")
        if any(ord(char) < 33 for char in api_key):
            raise CzechESbirkaRegistrySyncError("API key contains invalid characters")
        return api_key.strip()

    def fetch_page(
        self,
        registry_type: str,
        *,
        registry_endpoint_path: str,
        api_key: str,
        start: int = 0,
        count: int = 100,
        list_key: str = "seznam",
        sort: tuple[str, ...] = (),
    ) -> RegistryPage:
        self._approved_source()
        if registry_type not in _ALLOWED_REGISTRIES:
            raise CzechESbirkaRegistrySyncError("unsupported e-Sbírka registry type")
        path = self._validate_path(registry_endpoint_path)
        key = self._validate_key(api_key)
        if not isinstance(start, int) or start < 0:
            raise ValueError("start must be a non-negative integer")
        if not isinstance(count, int) or not 1 <= count <= 1000:
            raise ValueError("count must be between 1 and 1000")
        if not isinstance(list_key, str) or not list_key or len(list_key) > 100:
            raise ValueError("list_key must be a non-empty string")
        if len(sort) > 10 or any(not isinstance(item, str) or not item for item in sort):
            raise ValueError("sort must contain at most 10 non-empty strings")
        params = {
            "typRejstriku": registry_type,
            "start": str(start),
            "pocet": str(count),
        }
        if sort:
            params["razeni"] = ",".join(sort)
        url = self.BASE_URL + path + "?" + urlencode(params)
        headers = {
            "Accept": "application/json",
            "esel-api-access-key": key,
            "User-Agent": "GLOBALBROKERAI-WORLDCORE/1.0.0",
        }
        try:
            status, raw, content_type = self.transport(url, headers, self.timeout)
        except CzechESbirkaRegistrySyncError:
            raise
        except Exception as exc:
            raise CzechESbirkaRegistrySyncError(
                f"registry transport adapter failed: {type(exc).__name__}"
            ) from exc
        if status != 200:
            raise CzechESbirkaRegistrySyncError(f"unexpected registry HTTP status: {status}")
        if not isinstance(raw, bytes) or not raw or len(raw) > self.max_response_bytes:
            raise CzechESbirkaRegistrySyncError("registry response is empty or too large")
        if "json" not in (content_type or "").lower():
            raise CzechESbirkaRegistrySyncError("registry response is not JSON")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CzechESbirkaRegistrySyncError("registry returned invalid UTF-8 JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get(list_key), list):
            raise CzechESbirkaRegistrySyncError(
                f"registry schema mismatch: expected array field {list_key!r}"
            )
        records = data[list_key]
        if len(records) > count or any(not isinstance(item, dict) for item in records):
            raise CzechESbirkaRegistrySyncError("registry page has invalid item count or shape")
        return RegistryPage(
            registry_type=registry_type,
            start=start,
            requested_count=count,
            returned_count=len(records),
            records=tuple(records),
            raw_sha256=hashlib.sha256(raw).hexdigest(),
        )

    @staticmethod
    def _normalize_item(item: dict[str, Any]) -> dict[str, Any]:
        stale_url = item.get("staleUrl")
        identifier = item.get("kodDokumentuSbírky") or item.get("kodDokumentuSbirky")
        title = item.get("nazev")
        if not all(isinstance(value, str) and value.strip()
                   for value in (stale_url, identifier, title)):
            raise CzechESbirkaRegistrySyncError(
                "registry item lacks staleUrl, official identifier or title"
            )
        parsed = urlparse(stale_url)
        if parsed.scheme or parsed.netloc or not stale_url.startswith("/"):
            raise CzechESbirkaRegistrySyncError("registry staleUrl must be a relative path")
        if ".." in stale_url.split("/") or len(stale_url) > 1000:
            raise CzechESbirkaRegistrySyncError("registry staleUrl is unsafe")
        registry_info = item.get("dokumentySbírkyRejstrikInfo")
        registry_date = None
        if isinstance(registry_info, list) and registry_info:
            first = registry_info[0]
            if isinstance(first, dict):
                registry_date = first.get("datum")
        payload_json = _canonical(item)
        payload_hash = hashlib.sha256(payload_json.encode("utf-8")).hexdigest()
        record_id = "CZ:ESBIRKA:" + hashlib.sha256(
            stale_url.encode("utf-8")
        ).hexdigest()
        return {
            "record_id": record_id,
            "stale_url": stale_url,
            "official_identifier": identifier.strip(),
            "title": title.strip(),
            "registry_date": registry_date,
            "payload_json": payload_json,
            "payload_sha256": payload_hash,
        }

    def _create_checkpoints(self, db: sqlite3.Connection, registry_type: str,
                            created_at: str) -> int:
        total = db.execute(
            "SELECT COUNT(*) FROM cz_esbirka_registry_items WHERE registry_type=?",
            (registry_type,),
        ).fetchone()[0]
        made = 0
        last = db.execute(
            "SELECT MAX(committed_unique) FROM cz_esbirka_registry_checkpoints "
            "WHERE registry_type=?", (registry_type,)
        ).fetchone()[0] or 0
        target = total // 1000
        while last < target:
            number = last + 1000
            first_row = db.execute(
                "SELECT record_id FROM cz_esbirka_registry_items WHERE registry_type=? "
                "ORDER BY rowid LIMIT 1 OFFSET ?",
                (registry_type, number - 1000),
            ).fetchone()
            last_row = db.execute(
                "SELECT record_id FROM cz_esbirka_registry_items WHERE registry_type=? "
                "ORDER BY rowid LIMIT 1 OFFSET ?",
                (registry_type, number - 1),
            ).fetchone()
            if first_row is None or last_row is None:
                raise CzechESbirkaRegistrySyncError("checkpoint boundary records are missing")
            previous = db.execute(
                "SELECT checkpoint_hash FROM cz_esbirka_registry_checkpoints "
                "WHERE registry_type=? ORDER BY committed_unique DESC LIMIT 1",
                (registry_type,),
            ).fetchone()
            previous_hash = previous["checkpoint_hash"] if previous else None
            checkpoint_id = f"{registry_type}:{number}"
            checkpoint_data = {
                "checkpoint_id": checkpoint_id,
                "registry_type": registry_type,
                "committed_unique": number,
                "first_record_id": first_row["record_id"],
                "last_record_id": last_row["record_id"],
                "previous_hash": previous_hash,
                "created_at": created_at,
            }
            digest = hashlib.sha256(_canonical(checkpoint_data).encode("utf-8")).hexdigest()
            db.execute("""
                INSERT INTO cz_esbirka_registry_checkpoints(
                    checkpoint_id, registry_type, committed_unique,
                    first_record_id, last_record_id, previous_hash,
                    checkpoint_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                checkpoint_id, registry_type, number,
                first_row["record_id"], last_row["record_id"],
                previous_hash, digest, created_at,
            ))
            last = number
            made += 1
        return made

    def stage_page(self, page: RegistryPage) -> dict[str, int]:
        inserted = updated = unchanged = conflicts = 0
        checkpoints_created = 0
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for raw_item in page.records:
                item = self._normalize_item(raw_item)
                existing = db.execute(
                    "SELECT payload_sha256 FROM cz_esbirka_registry_items "
                    "WHERE record_id=?", (item["record_id"],)
                ).fetchone()
                if existing:
                    if existing["payload_sha256"] == item["payload_sha256"]:
                        db.execute(
                            "UPDATE cz_esbirka_registry_items SET last_seen_at=? "
                            "WHERE record_id=?", (now, item["record_id"])
                        )
                        unchanged += 1
                        continue
                    db.execute("ROLLBACK")
                    raise CzechESbirkaRegistrySyncError(
                        "registry item changed for same stable staleUrl; manual version review required"
                    )
                db.execute("""
                    INSERT INTO cz_esbirka_registry_items(
                        record_id, registry_type, jurisdiction_id, stale_url,
                        official_identifier, title, registry_date, payload_json,
                        payload_sha256, first_seen_at, last_seen_at
                    ) VALUES (?, ?, 'CZ', ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    item["record_id"], page.registry_type, item["stale_url"],
                    item["official_identifier"], item["title"], item["registry_date"],
                    item["payload_json"], item["payload_sha256"], now, now,
                ))
                inserted += 1
            checkpoints_created = self._create_checkpoints(db, page.registry_type, now)
            db.commit()
        return {
            "inserted_unique": inserted,
            "updated": updated,
            "unchanged": unchanged,
            "conflicts": conflicts,
            "checkpoints_created": checkpoints_created,
        }

    def _save_run(self, run_id: str, registry_type: str,
                  next_start: int, completed: bool) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as db:
            existing = db.execute(
                "SELECT registry_type FROM cz_esbirka_registry_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if existing and existing["registry_type"] != registry_type:
                raise CzechESbirkaRegistrySyncError(
                    "run_id is already assigned to a different registry type"
                )
            db.execute("""
                INSERT INTO cz_esbirka_registry_runs(run_id, registry_type, next_start,
                    completed, updated_at) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET next_start=excluded.next_start,
                    completed=excluded.completed, updated_at=excluded.updated_at
            """, (run_id, registry_type, next_start, int(completed), now))

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT run_id, registry_type, next_start, completed, updated_at "
                "FROM cz_esbirka_registry_runs WHERE run_id=?", (run_id,)
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["completed"] = bool(result["completed"])
        return result

    def sync_registry(
        self,
        registry_type: str,
        *,
        registry_endpoint_path: str,
        api_key: str,
        run_id: str,
        page_size: int = 100,
        max_pages: int = 100,
        start: int = 0,
        list_key: str = "seznam",
    ) -> dict[str, Any]:
        if not isinstance(run_id, str) or not run_id.strip() or len(run_id) > 200:
            raise ValueError("run_id must contain 1 to 200 characters")
        if not isinstance(max_pages, int) or not 1 <= max_pages <= 10000:
            raise ValueError("max_pages must be between 1 and 10000")
        if not isinstance(start, int) or start < 0:
            raise ValueError("start must be non-negative")
        current = start
        seen_page_hashes: set[str] = set()
        total_seen = total_inserted = total_unchanged = pages = 0
        complete = False
        while pages < max_pages:
            page = self.fetch_page(
                registry_type,
                registry_endpoint_path=registry_endpoint_path,
                api_key=api_key,
                start=current,
                count=page_size,
                list_key=list_key,
            )
            if page.raw_sha256 in seen_page_hashes and page.returned_count:
                raise CzechESbirkaRegistrySyncError("repeated page detected; stopping to avoid infinite loop")
            seen_page_hashes.add(page.raw_sha256)
            staged = self.stage_page(page)
            pages += 1
            total_seen += page.returned_count
            total_inserted += staged["inserted_unique"]
            total_unchanged += staged["unchanged"]
            current += page.returned_count
            complete = page.returned_count < page_size
            self._save_run(run_id, registry_type, current, complete)
            if complete:
                break
        return {
            "run_id": run_id,
            "jurisdiction_id": "CZ",
            "registry_type": registry_type,
            "pages_fetched": pages,
            "records_seen": total_seen,
            "unique_records_staged": total_inserted,
            "unchanged_records": total_unchanged,
            "next_start": current,
            "complete": complete,
            "source_verified": False,
            "legal_content_verified": False,
            "full_corpus_complete": False,
        }

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            total = db.execute(
                "SELECT COUNT(*) FROM cz_esbirka_registry_items"
            ).fetchone()[0]
            by_type = db.execute(
                "SELECT registry_type, COUNT(*) AS count FROM "
                "cz_esbirka_registry_items GROUP BY registry_type ORDER BY registry_type"
            ).fetchall()
            runs = db.execute(
                "SELECT COUNT(*) FROM cz_esbirka_registry_runs"
            ).fetchone()[0]
            checkpoints = db.execute(
                "SELECT COUNT(*) FROM cz_esbirka_registry_checkpoints"
            ).fetchone()[0]
        return {
            "staged_unique_registry_items": total,
            "by_registry_type": [dict(row) for row in by_type],
            "sync_runs": runs,
            "checkpoint_count": checkpoints,
            "checkpoint_interval": 1000,
            "source_verified": False,
            "legal_content_verified": False,
        }

    def verify_checkpoints(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM cz_esbirka_registry_checkpoints "
                "ORDER BY registry_type, committed_unique"
            ).fetchall()
            totals = db.execute(
                "SELECT registry_type, COUNT(*) AS count FROM "
                "cz_esbirka_registry_items GROUP BY registry_type"
            ).fetchall()
        previous: dict[str, str | None] = {}
        findings: list[dict[str, str]] = []
        for row in rows:
            expected_previous = previous.get(row["registry_type"])
            data = {
                "checkpoint_id": row["checkpoint_id"],
                "registry_type": row["registry_type"],
                "committed_unique": row["committed_unique"],
                "first_record_id": row["first_record_id"],
                "last_record_id": row["last_record_id"],
                "previous_hash": row["previous_hash"],
                "created_at": row["created_at"],
            }
            digest = hashlib.sha256(_canonical(data).encode("utf-8")).hexdigest()
            if row["previous_hash"] != expected_previous:
                findings.append({"checkpoint_id": row["checkpoint_id"],
                                 "code": "CHECKPOINT_CHAIN_MISMATCH"})
            if digest != row["checkpoint_hash"]:
                findings.append({"checkpoint_id": row["checkpoint_id"],
                                 "code": "CHECKPOINT_HASH_MISMATCH"})
            previous[row["registry_type"]] = row["checkpoint_hash"]
        for item in totals:
            expected = item["count"] // 1000
            actual = sum(1 for row in rows
                         if row["registry_type"] == item["registry_type"])
            if expected != actual:
                findings.append({"checkpoint_id": item["registry_type"],
                                 "code": "CHECKPOINT_COUNT_MISMATCH"})
        return {
            "checkpoint_count": len(rows),
            "finding_count": len(findings),
            "findings": findings,
            "checkpoint_integrity_verified": bool(rows) and not findings,
        }
