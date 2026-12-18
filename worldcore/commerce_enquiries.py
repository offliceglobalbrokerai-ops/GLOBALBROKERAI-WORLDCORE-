"""Persist non-binding sales enquiries for planned WORLDCORE offerings.

This is a lead-management primitive, not checkout, an order, a quote, or a payment
instruction. It stores no payment credentials and never marks an offering sellable.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from worldcore.commerce_catalog import get_offering

_ALLOWED_STATUSES = frozenset({"open", "qualified", "closed", "withdrawn"})


class CommerceEnquiryStore:
    """SQLite store for non-binding enquiries about planned commercial offerings."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw_path = str(database_path)
        self._lock = RLock()
        self._uri = raw_path == ":memory:"
        self.database_path = (
            "file:worldcore_enquiries_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._uri else raw_path
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._uri else None
        if not self._uri:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, uri=self._uri)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS commerce_enquiries (
                    enquiry_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    offering_id TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open'
                        CHECK(status IN ('open', 'qualified', 'closed', 'withdrawn')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_enquiries_customer
                    ON commerce_enquiries(customer_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_commerce_enquiries_status
                    ON commerce_enquiries(status, created_at);
                CREATE TABLE IF NOT EXISTS commerce_enquiry_status_audit (
                    audit_id TEXT PRIMARY KEY,
                    enquiry_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    previous_status TEXT NOT NULL,
                    new_status TEXT NOT NULL,
                    changed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    FOREIGN KEY(enquiry_id) REFERENCES commerce_enquiries(enquiry_id)
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_enquiry_audit_enquiry
                    ON commerce_enquiry_status_audit(enquiry_id, changed_at);
            """)

    def create(self, *, customer_id: str, offering_id: str, message: str = "") -> dict[str, Any]:
        customer = customer_id.strip()
        note = message.strip()
        if not customer or len(customer) > 200:
            raise ValueError("customer_id must contain 1 to 200 characters")
        if len(note) > 4000:
            raise ValueError("message must be at most 4000 characters")
        offering = get_offering(offering_id)
        if offering is None:
            raise KeyError("Unknown offering")
        if offering.permanently_free:
            raise ValueError("Free Core does not require a sales enquiry")
        if offering.availability != "planned":
            raise ValueError("Only planned offerings may receive pre-release enquiries")
        enquiry_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO commerce_enquiries
                   (enquiry_id, customer_id, offering_id, message)
                   VALUES (?, ?, ?, ?)""",
                (enquiry_id, customer, offering_id, note),
            )
            row = connection.execute(
                "SELECT * FROM commerce_enquiries WHERE enquiry_id = ?", (enquiry_id,)
            ).fetchone()
        return dict(row)

    def get(self, enquiry_id: str, *, customer_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT * FROM commerce_enquiries
                   WHERE enquiry_id = ? AND customer_id = ?""",
                (enquiry_id, customer_id.strip()),
            ).fetchone()
        return dict(row) if row else None

    def list_for_customer(self, customer_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT * FROM commerce_enquiries WHERE customer_id = ?
                   ORDER BY created_at DESC, enquiry_id DESC LIMIT ?""",
                (customer_id.strip(), limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_by_id(self, enquiry_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM commerce_enquiries WHERE enquiry_id = ?", (enquiry_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_all(
        self, *, limit: int = 50, offset: int = 0, status: str | None = None
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("limit must be 1..100 and offset must be non-negative")
        if status is not None and status not in _ALLOWED_STATUSES:
            raise ValueError("Unsupported enquiry status")
        with self._lock, self._connect() as connection:
            if status is None:
                rows = connection.execute(
                    """SELECT * FROM commerce_enquiries
                       ORDER BY created_at DESC, enquiry_id DESC LIMIT ? OFFSET ?""",
                    (limit, offset),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM commerce_enquiries WHERE status = ?
                       ORDER BY created_at DESC, enquiry_id DESC LIMIT ? OFFSET ?""",
                    (status, limit, offset),
                ).fetchall()
        return [dict(row) for row in rows]

    def update_status(
        self, enquiry_id: str, *, status: str, actor_id: str
    ) -> dict[str, Any] | None:
        if status not in _ALLOWED_STATUSES:
            raise ValueError("Unsupported enquiry status")
        actor = actor_id.strip() if isinstance(actor_id, str) else ""
        if not actor or len(actor) > 200:
            raise ValueError("A valid audit actor ID is required")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT status FROM commerce_enquiries WHERE enquiry_id = ?",
                (enquiry_id,),
            ).fetchone()
            if current is None:
                return None
            previous = str(current["status"])
            if previous != status:
                connection.execute(
                    """UPDATE commerce_enquiries SET status = ?,
                       updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                       WHERE enquiry_id = ?""",
                    (status, enquiry_id),
                )
                connection.execute(
                    """INSERT INTO commerce_enquiry_status_audit
                       (audit_id, enquiry_id, actor_id, previous_status, new_status)
                       VALUES (?, ?, ?, ?, ?)""",
                    (str(uuid4()), enquiry_id, actor, previous, status),
                )
            row = connection.execute(
                "SELECT * FROM commerce_enquiries WHERE enquiry_id = ?", (enquiry_id,)
            ).fetchone()
        return dict(row) if row else None

    def audit_history(
        self, *, enquiry_id: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as connection:
            if enquiry_id is None:
                rows = connection.execute(
                    """SELECT * FROM commerce_enquiry_status_audit
                       ORDER BY changed_at DESC, audit_id DESC LIMIT ?""",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT * FROM commerce_enquiry_status_audit
                       WHERE enquiry_id = ?
                       ORDER BY changed_at DESC, audit_id DESC LIMIT ?""",
                    (enquiry_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]
