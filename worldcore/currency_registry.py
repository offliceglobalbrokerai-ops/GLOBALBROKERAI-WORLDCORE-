"""Versioned currency metadata; only independently reviewed entries are active."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_CODE = re.compile(r"^[A-Z]{3}$")
_NUMERIC = re.compile(r"^[0-9]{3}$")


def _review_time(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc:
        raise ValueError("reviewed_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("reviewed_at must include a timezone")
    return parsed.isoformat()


class CurrencyRegistry:
    """Immutable versioned currency metadata with two-person activation."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._uri = raw == ":memory:"
        self.database_path = (
            "file:worldcore_currency_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._uri else raw
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._uri else None
        if not self._uri:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS commerce_currencies (
                    currency_code TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version > 0),
                    display_name TEXT NOT NULL,
                    numeric_code TEXT,
                    minor_unit INTEGER NOT NULL CHECK(minor_unit BETWEEN 0 AND 4),
                    status TEXT NOT NULL CHECK(status IN ('draft','active','retired')),
                    created_by TEXT NOT NULL,
                    approved_by TEXT,
                    source_reference TEXT,
                    reviewed_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    PRIMARY KEY(currency_code,version)
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_currency_status
                    ON commerce_currencies(currency_code,status,version DESC);
                CREATE TABLE IF NOT EXISTS commerce_currency_audit (
                    sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL UNIQUE,
                    currency_code TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._uri)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _audit(db, code: str, version: int, actor: str, action: str,
               previous: str | None, new: str) -> None:
        db.execute(
            """INSERT INTO commerce_currency_audit
               (audit_id,currency_code,version,actor_id,action,previous_status,new_status)
               VALUES (?,?,?,?,?,?,?)""",
            (str(uuid4()), code, version, actor, action, previous, new),
        )

    def create_draft(self, *, currency_code: str, display_name: str, minor_unit: int,
                     created_by: str, numeric_code: str | None = None) -> dict[str, Any]:
        code = currency_code.strip().upper()
        name = display_name.strip()
        actor = created_by.strip()
        numeric = numeric_code.strip() if numeric_code else None
        if not _CODE.fullmatch(code):
            raise ValueError("currency_code must be a three-letter code")
        if not name or len(name) > 120:
            raise ValueError("display_name must contain 1 to 120 characters")
        if isinstance(minor_unit, bool) or not isinstance(minor_unit, int) or not 0 <= minor_unit <= 4:
            raise ValueError("minor_unit must be an integer from 0 to 4")
        if numeric is not None and not _NUMERIC.fullmatch(numeric):
            raise ValueError("numeric_code must contain three digits")
        if not actor or len(actor) > 200:
            raise ValueError("created_by must contain 1 to 200 characters")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute(
                "SELECT MAX(version) AS version FROM commerce_currencies WHERE currency_code=?",
                (code,),
            ).fetchone()["version"]
            version = int(latest or 0) + 1
            db.execute(
                """INSERT INTO commerce_currencies
                   (currency_code,version,display_name,numeric_code,minor_unit,status,created_by)
                   VALUES (?,?,?,?,?,'draft',?)""",
                (code, version, name, numeric, minor_unit, actor),
            )
            self._audit(db, code, version, actor, "draft_created", None, "draft")
            row = db.execute(
                "SELECT * FROM commerce_currencies WHERE currency_code=? AND version=?",
                (code, version),
            ).fetchone()
        return dict(row)

    def approve(self, currency_code: str, version: int, *, approver_id: str,
                source_reference: str, reviewed_at: str) -> dict[str, Any] | None:
        code = currency_code.strip().upper()
        actor = approver_id.strip()
        source = source_reference.strip()
        reviewed = _review_time(reviewed_at)
        if not _CODE.fullmatch(code) or version < 1:
            raise ValueError("Invalid currency code or version")
        if not actor or len(actor) > 200 or not source or len(source) > 1000:
            raise ValueError("Approver and source reference are required")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM commerce_currencies WHERE currency_code=? AND version=?",
                (code, version),
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "draft":
                raise ValueError("Only draft currency metadata can be approved")
            if row["created_by"] == actor:
                raise ValueError("Currency metadata creator cannot approve their own record")
            previous_active = db.execute(
                "SELECT version FROM commerce_currencies WHERE currency_code=? AND status='active'",
                (code,),
            ).fetchall()
            db.execute(
                """UPDATE commerce_currencies SET status='retired',
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE currency_code=? AND status='active'""",
                (code,),
            )
            for old_version in previous_active:
                self._audit(db, code, int(old_version["version"]), actor,
                            "metadata_replaced", "active", "retired")
            db.execute(
                """UPDATE commerce_currencies SET status='active',approved_by=?,
                   source_reference=?,reviewed_at=?,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE currency_code=? AND version=?""",
                (actor, source, reviewed, code, version),
            )
            self._audit(db, code, version, actor, "metadata_approved",
                        "draft", "active")
            result = db.execute(
                "SELECT * FROM commerce_currencies WHERE currency_code=? AND version=?",
                (code, version),
            ).fetchone()
        return dict(result)

    def get_active(self, currency_code: str) -> dict[str, Any] | None:
        code = currency_code.strip().upper()
        if not _CODE.fullmatch(code):
            raise ValueError("currency_code must be a three-letter code")
        with self._lock, self._connect() as db:
            row = db.execute(
                """SELECT * FROM commerce_currencies WHERE currency_code=?
                   AND status='active' ORDER BY version DESC LIMIT 1""",
                (code,),
            ).fetchone()
        return dict(row) if row else None

    def list_admin(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT * FROM commerce_currencies
                   ORDER BY currency_code,version DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def audit_history(self, currency_code: str, *, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT * FROM commerce_currency_audit WHERE currency_code=?
                   ORDER BY sequence_id DESC LIMIT ?""",
                (currency_code.strip().upper(), limit),
            ).fetchall()
        return [dict(row) for row in rows]
