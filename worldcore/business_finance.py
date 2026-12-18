"""Tenant-scoped invoice issuance and immutable double-entry journal primitives.

This module deliberately does not calculate statutory tax or process payments.
Tax amounts are supplied as reviewed line values and issuance requires a
jurisdiction-specific review reference. The reference is evidence metadata, not
a certification that the tax treatment is legally correct.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4
from datetime import date

_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MAX_AMOUNT = 9_000_000_000_000_000


def _clean_text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    result = value.strip()
    if not result or len(result) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return result


def _validate_lines(lines: list[dict[str, Any]]) -> tuple[str, int, int]:
    if not isinstance(lines, list) or not 1 <= len(lines) <= 200:
        raise ValueError("An invoice must contain between 1 and 200 lines")
    normalized: list[dict[str, Any]] = []
    net_total = 0
    tax_total = 0
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("Invoice lines must be objects")
        description = _clean_text(line.get("description"), "Line description", 300)
        net = line.get("net_minor")
        tax = line.get("tax_minor", 0)
        if isinstance(net, bool) or not isinstance(net, int) or not 1 <= net <= _MAX_AMOUNT:
            raise ValueError("Line net_minor must be a positive integer in minor currency units")
        if isinstance(tax, bool) or not isinstance(tax, int) or not 0 <= tax <= _MAX_AMOUNT:
            raise ValueError("Line tax_minor must be a non-negative integer in minor currency units")
        if net + tax > _MAX_AMOUNT:
            raise ValueError("Invoice line total exceeds the supported amount")
        net_total += net
        tax_total += tax
        if net_total + tax_total > _MAX_AMOUNT:
            raise ValueError("Invoice total exceeds the supported amount")
        normalized.append({"description": description, "net_minor": net, "tax_minor": tax})
    return json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":")), net_total, tax_total


class BusinessFinanceStore:
    """SQLite invoice and immutable journal store scoped to organization tenants."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_finance_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._memory else raw
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._memory else None
        if not self._memory:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._memory)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS finance_invoices (
                    invoice_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    invoice_number TEXT NOT NULL,
                    customer_ref TEXT,
                    currency_code TEXT NOT NULL CHECK(length(currency_code)=3),
                    due_date TEXT NOT NULL,
                    lines_json TEXT NOT NULL,
                    net_minor INTEGER NOT NULL CHECK(net_minor > 0),
                    tax_minor INTEGER NOT NULL CHECK(tax_minor >= 0),
                    total_minor INTEGER NOT NULL CHECK(total_minor > 0),
                    status TEXT NOT NULL CHECK(status IN ('draft','issued','void')),
                    tax_review_reference TEXT,
                    journal_entry_id TEXT,
                    created_by TEXT NOT NULL,
                    issued_by TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    issued_at TEXT,
                    UNIQUE(tenant_id, invoice_number)
                );
                CREATE INDEX IF NOT EXISTS idx_finance_invoice_tenant_status
                    ON finance_invoices(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS finance_journal_entries (
                    journal_entry_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    currency_code TEXT NOT NULL CHECK(length(currency_code)=3),
                    memo TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,source_type,source_id)
                );
                CREATE TABLE IF NOT EXISTS finance_journal_lines (
                    journal_line_id TEXT PRIMARY KEY,
                    journal_entry_id TEXT NOT NULL REFERENCES finance_journal_entries(journal_entry_id),
                    tenant_id TEXT NOT NULL,
                    account_code TEXT NOT NULL,
                    debit_minor INTEGER NOT NULL DEFAULT 0 CHECK(debit_minor >= 0),
                    credit_minor INTEGER NOT NULL DEFAULT 0 CHECK(credit_minor >= 0),
                    CHECK((debit_minor > 0 AND credit_minor = 0) OR
                          (credit_minor > 0 AND debit_minor = 0))
                );
                CREATE INDEX IF NOT EXISTS idx_finance_journal_tenant
                    ON finance_journal_entries(tenant_id,created_at DESC);
                CREATE TABLE IF NOT EXISTS finance_audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    invoice_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_finance_audit_tenant
                    ON finance_audit_events(tenant_id,event_id DESC);
                CREATE TRIGGER IF NOT EXISTS finance_journal_entries_no_update
                    BEFORE UPDATE ON finance_journal_entries BEGIN
                    SELECT RAISE(ABORT,'journal entries are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS finance_journal_entries_no_delete
                    BEFORE DELETE ON finance_journal_entries BEGIN
                    SELECT RAISE(ABORT,'journal entries are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS finance_journal_lines_no_update
                    BEFORE UPDATE ON finance_journal_lines BEGIN
                    SELECT RAISE(ABORT,'journal lines are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS finance_journal_lines_no_delete
                    BEFORE DELETE ON finance_journal_lines BEGIN
                    SELECT RAISE(ABORT,'journal lines are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS finance_audit_no_update
                    BEFORE UPDATE ON finance_audit_events BEGIN
                    SELECT RAISE(ABORT,'finance audit events are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS finance_audit_no_delete
                    BEFORE DELETE ON finance_audit_events BEGIN
                    SELECT RAISE(ABORT,'finance audit events are immutable');
                END;
            """)

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        if "lines_json" in result:
            result["lines"] = json.loads(result.pop("lines_json"))
        return result

    def create_invoice(
        self, *, tenant_id: str, actor_id: str, invoice_number: str,
        currency_code: str, due_date: str, lines: list[dict[str, Any]],
        customer_ref: str | None = None,
    ) -> dict[str, Any]:
        tenant = _clean_text(tenant_id, "Tenant ID", 200)
        actor = _clean_text(actor_id, "Actor ID", 200)
        number = _clean_text(invoice_number, "Invoice number", 80)
        currency = currency_code.strip().upper() if isinstance(currency_code, str) else ""
        if not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter ISO currency code")
        try:
            parsed_due = date.fromisoformat(due_date)
        except (TypeError, ValueError) as exc:
            raise ValueError("due_date must be an ISO 8601 calendar date") from exc
        if parsed_due.isoformat() != due_date:
            raise ValueError("due_date must use YYYY-MM-DD format")
        customer = _clean_text(customer_ref, "Customer reference", 200) if customer_ref is not None else None
        encoded, net, tax = _validate_lines(lines)
        invoice_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    """INSERT INTO finance_invoices
                       (invoice_id,tenant_id,invoice_number,customer_ref,currency_code,due_date,
                        lines_json,net_minor,tax_minor,total_minor,status,created_by)
                       VALUES (?,?,?,?,?,?,?,?,?,?,'draft',?)""",
                    (invoice_id,tenant,number,customer,currency,due_date,encoded,net,tax,net+tax,actor),
                )
                db.execute(
                    """INSERT INTO finance_audit_events
                       (tenant_id,invoice_id,actor_id,action,details_json)
                       VALUES (?,?,?,'invoice_created',?)""",
                    (tenant,invoice_id,actor,json.dumps({"invoice_number":number,"currency_code":currency})),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Invoice number already exists in this organization") from exc
            row = db.execute("SELECT * FROM finance_invoices WHERE invoice_id=?", (invoice_id,)).fetchone()
        return self._decode(row) or {}

    def issue_invoice(
        self, *, tenant_id: str, invoice_id: str, actor_id: str,
        tax_review_reference: str,
    ) -> dict[str, Any] | None:
        tenant = _clean_text(tenant_id, "Tenant ID", 200)
        actor = _clean_text(actor_id, "Actor ID", 200)
        evidence = _clean_text(tax_review_reference, "Tax review reference", 1000)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM finance_invoices WHERE tenant_id=? AND invoice_id=?",
                (tenant,invoice_id),
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "draft":
                raise ValueError("Only draft invoices can be issued")
            journal_id = str(uuid4())
            db.execute(
                """INSERT INTO finance_journal_entries
                   (journal_entry_id,tenant_id,source_type,source_id,currency_code,memo,actor_id)
                   VALUES (?,?,'invoice',?,?,?,?)""",
                (journal_id,tenant,invoice_id,row["currency_code"],f"Invoice {row['invoice_number']}",actor),
            )
            # One currency per journal entry. Values are integer minor units only.
            total = int(row["total_minor"])
            net = int(row["net_minor"])
            tax = int(row["tax_minor"])
            journal_lines = [
                ("1100-AR", total, 0),
                ("4000-REVENUE", 0, net),
            ]
            if tax:
                journal_lines.append(("2200-TAX-PAYABLE", 0, tax))
            debit_total = sum(item[1] for item in journal_lines)
            credit_total = sum(item[2] for item in journal_lines)
            if debit_total != credit_total:
                raise ValueError("Journal entry is not balanced")
            for account_code, debit, credit in journal_lines:
                db.execute(
                    """INSERT INTO finance_journal_lines
                       (journal_line_id,journal_entry_id,tenant_id,account_code,debit_minor,credit_minor)
                       VALUES (?,?,?,?,?,?)""",
                    (str(uuid4()),journal_id,tenant,account_code,debit,credit),
                )
            db.execute(
                """UPDATE finance_invoices SET status='issued',tax_review_reference=?,
                   journal_entry_id=?,issued_by=?,issued_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE tenant_id=? AND invoice_id=? AND status='draft'""",
                (evidence,journal_id,actor,tenant,invoice_id),
            )
            db.execute(
                """INSERT INTO finance_audit_events
                   (tenant_id,invoice_id,actor_id,action,details_json)
                   VALUES (?,?,?,'invoice_issued',?)""",
                (tenant,invoice_id,actor,json.dumps({
                    "journal_entry_id":journal_id,"tax_review_reference":evidence,
                    "total_minor":total,"currency_code":row["currency_code"],
                })),
            )
            updated = db.execute(
                "SELECT * FROM finance_invoices WHERE tenant_id=? AND invoice_id=?",
                (tenant,invoice_id),
            ).fetchone()
        return self._decode(updated)

    def get_invoice(self, *, tenant_id: str, invoice_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM finance_invoices WHERE tenant_id=? AND invoice_id=?",
                (tenant_id,invoice_id),
            ).fetchone()
        return self._decode(row)

    def list_invoices(self, *, tenant_id: str, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if status is not None and status not in {"draft","issued","void"}:
            raise ValueError("Unsupported invoice status")
        with self._lock, self._connect() as db:
            if status:
                rows = db.execute(
                    """SELECT * FROM finance_invoices WHERE tenant_id=? AND status=?
                       ORDER BY created_at DESC,invoice_id DESC LIMIT ?""",
                    (tenant_id,status,limit),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM finance_invoices WHERE tenant_id=?
                       ORDER BY created_at DESC,invoice_id DESC LIMIT ?""",
                    (tenant_id,limit),
                ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def journal_entry(self, *, tenant_id: str, journal_entry_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            header = db.execute(
                "SELECT * FROM finance_journal_entries WHERE tenant_id=? AND journal_entry_id=?",
                (tenant_id,journal_entry_id),
            ).fetchone()
            if header is None:
                return None
            lines = db.execute(
                """SELECT account_code,debit_minor,credit_minor FROM finance_journal_lines
                   WHERE tenant_id=? AND journal_entry_id=? ORDER BY rowid""",
                (tenant_id,journal_entry_id),
            ).fetchall()
        result = dict(header)
        result["lines"] = [dict(line) for line in lines]
        result["debit_total_minor"] = sum(line["debit_minor"] for line in lines)
        result["credit_total_minor"] = sum(line["credit_minor"] for line in lines)
        return result

    def audit_history(self, *, tenant_id: str, invoice_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT event_id,tenant_id,invoice_id,actor_id,action,details_json,created_at
                   FROM finance_audit_events WHERE tenant_id=? AND invoice_id=?
                   ORDER BY event_id DESC LIMIT ?""",
                (tenant_id,invoice_id,limit),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result
