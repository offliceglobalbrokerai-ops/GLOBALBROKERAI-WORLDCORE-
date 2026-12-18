"""Versioned regional price books with explicit human review gates.

This module stores prices; it does not calculate taxes, convert currencies, charge cards,
or make a legal determination. Draft prices are never returned as customer-facing prices.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from worldcore.commerce_catalog import get_offering

_CURRENCY = re.compile(r"^[A-Z]{3}$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_JURISDICTION = re.compile(r"^(?:COUNTRY|[A-Z]{2}-[A-Z0-9]{1,6})$")
_INTERVALS = frozenset({"one_time", "month", "year", "usage_unit", "contract"})
_STATUSES = frozenset({"draft", "approved", "active", "retired"})


def _timestamp(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


class CommercePricingStore:
    """Immutable versioned price book; activation requires separate review and sale readiness."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._uri = raw == ":memory:"
        self.database_path = (
            "file:worldcore_commerce_pricing_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._uri else raw
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._uri else None
        if not self._uri:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS commerce_price_books (
                    price_id TEXT PRIMARY KEY,
                    offering_id TEXT NOT NULL,
                    country_code TEXT NOT NULL,
                    jurisdiction_code TEXT NOT NULL DEFAULT 'COUNTRY',
                    currency_code TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
                    billing_interval TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version > 0),
                    status TEXT NOT NULL CHECK(status IN ('draft','approved','active','retired')),
                    created_by TEXT NOT NULL,
                    approved_by TEXT,
                    activated_by TEXT,
                    sales_evidence_ref TEXT,
                    tax_evidence_ref TEXT,
                    payment_evidence_ref TEXT,
                    effective_from TEXT,
                    effective_until TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(offering_id,country_code,jurisdiction_code,currency_code,billing_interval,version)
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_price_lookup
                    ON commerce_price_books(offering_id,country_code,jurisdiction_code,currency_code,status,version DESC);
                CREATE TABLE IF NOT EXISTS commerce_price_audit (
                    sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL UNIQUE,
                    price_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    previous_status TEXT,
                    new_status TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    FOREIGN KEY(price_id) REFERENCES commerce_price_books(price_id)
                );
                CREATE INDEX IF NOT EXISTS idx_commerce_price_audit_history
                    ON commerce_price_audit(price_id,created_at);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._uri)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _record_audit(
        db: sqlite3.Connection, *, price_id: str, actor_id: str,
        action: str, previous_status: str | None, new_status: str,
    ) -> None:
        db.execute(
            """INSERT INTO commerce_price_audit
               (audit_id,price_id,actor_id,action,previous_status,new_status)
               VALUES (?,?,?,?,?,?)""",
            (str(uuid4()), price_id, actor_id, action, previous_status, new_status),
        )

    def create_draft(
        self, *, offering_id: str, country_code: str, currency_code: str,
        amount_minor: int, billing_interval: str, created_by: str,
        jurisdiction_code: str = "COUNTRY",
        effective_from: str, effective_until: str | None = None,
    ) -> dict[str, Any]:
        offering = get_offering(offering_id)
        if offering is None:
            raise KeyError("Unknown offering")
        if offering.permanently_free or offering.billing_model == "free":
            raise ValueError("Free Core cannot have a price")
        country, currency = country_code.strip().upper(), currency_code.strip().upper()
        jurisdiction = jurisdiction_code.strip().upper()
        actor = created_by.strip()
        if not _COUNTRY.fullmatch(country):
            raise ValueError("country_code must be a two-letter code")
        if not _JURISDICTION.fullmatch(jurisdiction) or (jurisdiction != "COUNTRY" and not jurisdiction.startswith(country + "-")):
            raise ValueError("jurisdiction_code must be COUNTRY or a matching ISO 3166-2 code")
        if not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter code")
        if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
            raise ValueError("amount_minor must be a positive integer in the currency's minor unit")
        if billing_interval not in _INTERVALS:
            raise ValueError("Unsupported billing_interval")
        if not actor or len(actor) > 200:
            raise ValueError("created_by must contain 1 to 200 characters")
        start = _timestamp(effective_from, "effective_from")
        end = _timestamp(effective_until, "effective_until") if effective_until else None
        if end and end <= start:
            raise ValueError("effective_until must be later than effective_from")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute(
                """SELECT MAX(version) AS version FROM commerce_price_books
                   WHERE offering_id=? AND country_code=? AND jurisdiction_code=?
                     AND currency_code=? AND billing_interval=?""",
                (offering_id, country, jurisdiction, currency, billing_interval),
            ).fetchone()["version"]
            version = int(latest or 0) + 1
            price_id = str(uuid4())
            db.execute(
                """INSERT INTO commerce_price_books
                   (price_id,offering_id,country_code,jurisdiction_code,currency_code,amount_minor,billing_interval,
                    version,status,created_by,effective_from,effective_until)
                   VALUES (?,?,?,?,?,?,?,?,'draft',?,?,?)""",
                (price_id, offering_id, country, jurisdiction, currency, amount_minor, billing_interval,
                 version, actor, start.isoformat(), end.isoformat() if end else None),
            )
            self._record_audit(
                db, price_id=price_id, actor_id=actor, action="draft_created",
                previous_status=None, new_status="draft",
            )
            return self._decode(db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone()) or {}

    def approve(
        self, price_id: str, *, approver_id: str, sales_evidence_ref: str,
        tax_evidence_ref: str, payment_evidence_ref: str,
    ) -> dict[str, Any] | None:
        approver = approver_id.strip()
        evidence = [x.strip() if isinstance(x, str) else "" for x in
                    (sales_evidence_ref, tax_evidence_ref, payment_evidence_ref)]
        if not approver or len(approver) > 200:
            raise ValueError("A valid approver ID is required")
        if any(not x or len(x) > 1000 for x in evidence):
            raise ValueError("Sales, tax and payment evidence references are all required")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "draft":
                raise ValueError("Only draft price records can be approved")
            if row["created_by"] == approver:
                raise ValueError("The price creator cannot approve their own price")
            db.execute(
                """UPDATE commerce_price_books SET status='approved',approved_by=?,
                   sales_evidence_ref=?,tax_evidence_ref=?,payment_evidence_ref=?,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE price_id=?""",
                (approver, *evidence, price_id),
            )
            self._record_audit(
                db, price_id=price_id, actor_id=approver, action="price_approved",
                previous_status="draft", new_status="approved",
            )
            return self._decode(db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone())

    def activate(self, price_id: str, *, actor_id: str) -> dict[str, Any] | None:
        actor = actor_id.strip()
        if not actor or len(actor) > 200:
            raise ValueError("A valid activating actor ID is required")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone()
            if row is None:
                return None
            if row["status"] != "approved":
                raise ValueError("Only separately approved prices can be activated")
            if row["approved_by"] == actor:
                raise ValueError("The price approver cannot activate the same price")
            offering = get_offering(row["offering_id"])
            if offering is None or offering.availability != "available" or offering.permanently_free:
                raise ValueError("Offering is not approved for sale; price remains inactive")
            now = datetime.now(timezone.utc)
            start = _timestamp(row["effective_from"], "effective_from")
            end = _timestamp(row["effective_until"], "effective_until") if row["effective_until"] else None
            if start > now or (end and now >= end):
                raise ValueError("Price is outside its effective period")
            previous_active = db.execute(
                """SELECT price_id FROM commerce_price_books
                   WHERE offering_id=? AND country_code=? AND jurisdiction_code=? AND currency_code=?
                     AND billing_interval=? AND status='active'""",
                (row["offering_id"], row["country_code"], row["jurisdiction_code"], row["currency_code"], row["billing_interval"]),
            ).fetchall()
            db.execute(
                """UPDATE commerce_price_books SET status='retired',
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE offering_id=? AND country_code=? AND jurisdiction_code=? AND currency_code=?
                     AND billing_interval=? AND status='active'""",
                (row["offering_id"], row["country_code"], row["jurisdiction_code"], row["currency_code"], row["billing_interval"]),
            )
            for old_price in previous_active:
                self._record_audit(
                    db, price_id=old_price["price_id"], actor_id=actor,
                    action="price_replaced", previous_status="active", new_status="retired",
                )
            db.execute(
                """UPDATE commerce_price_books SET status='active',activated_by=?,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE price_id=?""",
                (actor, price_id),
            )
            self._record_audit(
                db, price_id=price_id, actor_id=actor, action="price_activated",
                previous_status="approved", new_status="active",
            )
            return self._decode(db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone())

    def get_active(self, *, offering_id: str, country_code: str, currency_code: str,
                   jurisdiction_code: str = "COUNTRY", at: str | None = None) -> dict[str, Any] | None:
        offering = get_offering(offering_id)
        if offering is None or offering.availability != "available" or offering.permanently_free:
            return None
        now = _timestamp(at, "at") if at else datetime.now(timezone.utc)
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT * FROM commerce_price_books WHERE offering_id=? AND country_code=?
                   AND jurisdiction_code=? AND currency_code=? AND status='active' ORDER BY version DESC""",
                (offering_id, country_code.strip().upper(), jurisdiction_code.strip().upper(), currency_code.strip().upper()),
            ).fetchall()
        for row in rows:
            start = _timestamp(row["effective_from"], "effective_from")
            end = _timestamp(row["effective_until"], "effective_until") if row["effective_until"] else None
            if start <= now and (end is None or now < end):
                return self._decode(row)
        return None

    def get_by_id(self, price_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM commerce_price_books WHERE price_id=?", (price_id,)
            ).fetchone()
        return self._decode(row)

    def list_admin(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if status is not None and status not in _STATUSES:
            raise ValueError("Unsupported price status")
        with self._lock, self._connect() as db:
            if status is None:
                rows = db.execute(
                    "SELECT * FROM commerce_price_books ORDER BY created_at DESC,price_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM commerce_price_books WHERE status=?
                       ORDER BY created_at DESC,price_id DESC LIMIT ?""",
                    (status, limit),
                ).fetchall()
        return [dict(row) for row in rows]


    def audit_history(self, price_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT * FROM commerce_price_audit WHERE price_id=?
                   ORDER BY sequence_id DESC LIMIT ?""",
                (price_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]



def evaluate_commerce_region(
    rule_registry: Any, *, country_code: str, jurisdiction_code: str = "COUNTRY",
    at: str | None = None,
) -> dict[str, Any]:
    """Fail closed unless reviewed sales, tax and payment rules all explicitly allow."""
    country = country_code.strip().upper()
    if not _COUNTRY.fullmatch(country):
        raise ValueError("country_code must be a two-letter code")
    jurisdiction = jurisdiction_code.strip().upper()
    required = (("sales", "commerce.sales"), ("tax", "commerce.tax"),
                ("payments", "commerce.payments"))
    checks: dict[str, dict[str, Any]] = {}
    decisions: list[str] = []
    for rule_type, rule_id in required:
        result = rule_registry.evaluate(country, jurisdiction, rule_type, rule_id, at=at)
        rule = result.get("rule")
        checks[rule_type] = {
            "decision": result.get("decision", "manual_review_required"),
            "reason": result.get("reason", "invalid_rule_result"),
            "rule_version": rule.get("version") if isinstance(rule, dict) else None,
            "source_reference": rule.get("source_reference") if isinstance(rule, dict) else None,
        }
        decisions.append(checks[rule_type]["decision"])
    decision = ("deny" if "deny" in decisions else
                "allow" if all(value == "allow" for value in decisions) else
                "manual_review_required")
    return {
        "country_code": country, "jurisdiction_code": jurisdiction,
        "decision": decision, "checks": checks,
        "scope": "regional_rule_gate_only",
        "price_book_configured": None,
        "price_book_check": "not_evaluated_without_offering_and_currency",
        "legal_compliance_certified": False,
    }