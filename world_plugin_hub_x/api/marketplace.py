"""Authenticated, local-first service marketplace pilot.

This module connects real buyer demand with provider listings. It does not process
payments, escrow funds, verify providers, or guarantee transactions.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/hub", tags=["world-plugin-hub"])

_ZERO_DECIMAL_CURRENCIES = {
    "BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW",
    "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF",
}
_THREE_DECIMAL_CURRENCIES = {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}


def _currency_exponent(currency: str) -> int:
    code = currency.upper()
    if not code.isascii() or len(code) != 3 or not code.isalpha():
        raise ValueError("Currency must be a three-letter ISO-style code")
    if code in _ZERO_DECIMAL_CURRENCIES:
        return 0
    if code in _THREE_DECIMAL_CURRENCIES:
        return 3
    return 2


class ListingCreate(BaseModel):
    title: str = Field(min_length=5, max_length=140)
    description: str = Field(min_length=20, max_length=4000)
    category: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")
    price_amount: float | None = Field(default=None, gt=0, le=1_000_000)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    delivery_days: int | None = Field(default=None, ge=1, le=365)


class DemandCreate(BaseModel):
    title: str = Field(min_length=5, max_length=140)
    description: str = Field(min_length=20, max_length=4000)
    category: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9-]+$")
    budget_amount: float | None = Field(default=None, gt=0, le=1_000_000)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")


class QuoteCreate(BaseModel):
    amount: float = Field(gt=0, le=1_000_000)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    delivery_days: int = Field(ge=1, le=365)
    message: str = Field(min_length=20, max_length=3000)

class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(in_progress|delivered|completed)$")

class OrderMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=5000)

class OrderDisputeCreate(BaseModel):
    reason: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=20, max_length=4000)

class DisputeDecision(BaseModel):
    decision: str = Field(pattern="^(resolved_buyer|resolved_provider|closed_no_action)$")
    note: str = Field(default="", max_length=2000)


class MarketplaceStore:
    """SQLite persistence for listings, buyer demand, quotes and orders."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS hub_listings (
                    listing_id TEXT PRIMARY KEY,
                    provider_user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    price_amount REAL,
                    currency TEXT NOT NULL,
                    delivery_days INTEGER,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_hub_listings_category
                    ON hub_listings(category, status);
                CREATE TABLE IF NOT EXISTS hub_demands (
                    demand_id TEXT PRIMARY KEY,
                    buyer_user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    category TEXT NOT NULL,
                    budget_amount REAL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_hub_demands_category
                    ON hub_demands(category, status);
                CREATE TABLE IF NOT EXISTS hub_interests (
                    interest_id TEXT PRIMARY KEY,
                    demand_id TEXT NOT NULL REFERENCES hub_demands(demand_id),
                    listing_id TEXT NOT NULL REFERENCES hub_listings(listing_id),
                    provider_user_id TEXT NOT NULL,
                    buyer_user_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(demand_id, listing_id)
                );
                CREATE TABLE IF NOT EXISTS hub_quotes (
                    quote_id TEXT PRIMARY KEY,
                    demand_id TEXT NOT NULL REFERENCES hub_demands(demand_id),
                    listing_id TEXT NOT NULL REFERENCES hub_listings(listing_id),
                    provider_user_id TEXT NOT NULL,
                    buyer_user_id TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    currency TEXT NOT NULL,
                    delivery_days INTEGER NOT NULL CHECK(delivery_days > 0),
                    message TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending', 'accepted', 'rejected', 'withdrawn')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(demand_id, listing_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_quotes_buyer
                    ON hub_quotes(buyer_user_id, status);
                CREATE TABLE IF NOT EXISTS hub_orders (
                    order_id TEXT PRIMARY KEY,
                    quote_id TEXT NOT NULL UNIQUE REFERENCES hub_quotes(quote_id),
                    demand_id TEXT NOT NULL UNIQUE REFERENCES hub_demands(demand_id),
                    listing_id TEXT NOT NULL REFERENCES hub_listings(listing_id),
                    buyer_user_id TEXT NOT NULL,
                    provider_user_id TEXT NOT NULL,
                    agreed_amount REAL NOT NULL,
                    currency TEXT NOT NULL,
                    delivery_days INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'accepted',
                    payment_status TEXT NOT NULL DEFAULT 'not_integrated',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );

                CREATE TABLE IF NOT EXISTS hub_order_messages (
                    message_id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES hub_orders(order_id),
                    sender_user_id TEXT NOT NULL, message TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_hub_order_messages
                    ON hub_order_messages(order_id, created_at);
                CREATE TABLE IF NOT EXISTS hub_order_disputes (
                    dispute_id TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE REFERENCES hub_orders(order_id),
                    opened_by_user_id TEXT NOT NULL, reason TEXT NOT NULL,
                    description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
                    resolution TEXT, reviewer_user_id TEXT, resolution_note TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    resolved_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_hub_disputes_status
                    ON hub_order_disputes(status, created_at);

                CREATE TABLE IF NOT EXISTS hub_payment_events (
                    event_record_id TEXT PRIMARY KEY, provider TEXT NOT NULL,
                    provider_event_id TEXT NOT NULL, event_type TEXT NOT NULL,
                    order_id TEXT NOT NULL, amount_minor INTEGER NOT NULL,
                    currency TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(provider, provider_event_id)
                );
                CREATE TABLE IF NOT EXISTS hub_financial_ledger (
                    entry_id TEXT PRIMARY KEY, provider TEXT NOT NULL,
                    provider_event_id TEXT NOT NULL, order_id TEXT NOT NULL,
                    buyer_user_id TEXT NOT NULL, provider_user_id TEXT NOT NULL,
                    entry_type TEXT NOT NULL CHECK(entry_type IN ('capture','refund')),
                    gross_minor INTEGER NOT NULL, fee_minor INTEGER NOT NULL,
                    net_minor INTEGER NOT NULL, currency TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(provider, provider_event_id, entry_type)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_ledger_users
                    ON hub_financial_ledger(buyer_user_id, provider_user_id, created_at);
            """)

    @staticmethod
    def _public_listing(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in (
            "listing_id", "title", "description", "category", "price_amount",
            "currency", "delivery_days", "status", "created_at"
        )}

    def create_listing(self, user_id: str, payload: ListingCreate) -> dict[str, Any]:
        listing_id = str(uuid4())
        with self._connect() as db:
            db.execute(
                """INSERT INTO hub_listings
                   (listing_id, provider_user_id, title, description, category,
                    price_amount, currency, delivery_days)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (listing_id, user_id, payload.title.strip(), payload.description.strip(),
                 payload.category, payload.price_amount, payload.currency.upper(),
                 payload.delivery_days),
            )
            row = db.execute(
                "SELECT * FROM hub_listings WHERE listing_id = ?", (listing_id,)
            ).fetchone()
        return self._public_listing(row)

    def list_listings(self, category: str | None, limit: int) -> list[dict[str, Any]]:
        with self._connect() as db:
            if category:
                rows = db.execute(
                    """SELECT * FROM hub_listings WHERE status='active' AND category=?
                       ORDER BY created_at DESC LIMIT ?""", (category, limit)
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM hub_listings WHERE status='active'
                       ORDER BY created_at DESC LIMIT ?""", (limit,)
                ).fetchall()
        return [self._public_listing(row) for row in rows]

    def my_listings(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM hub_listings WHERE provider_user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        return [self._public_listing(row) for row in rows]

    def create_demand(self, user_id: str, payload: DemandCreate) -> dict[str, Any]:
        demand_id = str(uuid4())
        with self._connect() as db:
            db.execute(
                """INSERT INTO hub_demands
                   (demand_id, buyer_user_id, title, description, category,
                    budget_amount, currency)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (demand_id, user_id, payload.title.strip(), payload.description.strip(),
                 payload.category, payload.budget_amount, payload.currency.upper()),
            )
            row = db.execute(
                """SELECT demand_id, title, description, category, budget_amount,
                          currency, status, created_at
                   FROM hub_demands WHERE demand_id=?""", (demand_id,)
            ).fetchone()
        return dict(row)

    def list_demands(self, category: str | None, limit: int) -> list[dict[str, Any]]:
        with self._connect() as db:
            if category:
                rows = db.execute(
                    """SELECT demand_id, title, description, category, budget_amount,
                              currency, status, created_at
                       FROM hub_demands WHERE status='open' AND category=?
                       ORDER BY created_at DESC LIMIT ?""", (category, limit)
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT demand_id, title, description, category, budget_amount,
                              currency, status, created_at
                       FROM hub_demands WHERE status='open'
                       ORDER BY created_at DESC LIMIT ?""", (limit,)
                ).fetchall()
        return [dict(row) for row in rows]

    def my_demands(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT demand_id, title, description, category, budget_amount,
                          currency, status, created_at
                   FROM hub_demands WHERE buyer_user_id=? ORDER BY created_at DESC""",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def matches(self, demand_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            demand = db.execute(
                "SELECT category FROM hub_demands WHERE demand_id=? AND status='open'",
                (demand_id,),
            ).fetchone()
            if demand is None:
                raise KeyError("Open demand not found")
            rows = db.execute(
                """SELECT * FROM hub_listings WHERE status='active' AND category=?
                   ORDER BY created_at DESC LIMIT 50""", (demand["category"],)
            ).fetchall()
        return [self._public_listing(row) for row in rows]

    def express_interest(self, demand_id: str, listing_id: str, user_id: str) -> dict[str, Any]:
        with self._connect() as db:
            demand = db.execute(
                "SELECT buyer_user_id, category FROM hub_demands WHERE demand_id=? AND status='open'",
                (demand_id,),
            ).fetchone()
            listing = db.execute(
                """SELECT provider_user_id, category FROM hub_listings
                   WHERE listing_id=? AND status='active'""", (listing_id,)
            ).fetchone()
            if demand is None:
                raise KeyError("Open demand not found")
            if listing is None:
                raise KeyError("Active listing not found")
            if listing["provider_user_id"] != user_id:
                raise PermissionError("Only the listing owner can express interest")
            if demand["buyer_user_id"] == user_id:
                raise ValueError("A buyer cannot respond to their own demand")
            if demand["category"] != listing["category"]:
                raise ValueError("Listing category does not match the buyer demand")
            interest_id = str(uuid4())
            try:
                db.execute(
                    """INSERT INTO hub_interests
                       (interest_id, demand_id, listing_id, provider_user_id, buyer_user_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (interest_id, demand_id, listing_id, user_id, demand["buyer_user_id"]),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("This listing has already responded to the demand") from exc
            row = db.execute(
                """SELECT interest_id, demand_id, listing_id, status, created_at
                   FROM hub_interests WHERE interest_id=?""", (interest_id,)
            ).fetchone()
        return dict(row)

    def create_quote(
        self, demand_id: str, listing_id: str, user_id: str, payload: QuoteCreate
    ) -> dict[str, Any]:
        with self._connect() as db:
            demand = db.execute(
                """SELECT buyer_user_id, category, currency, budget_amount, status
                   FROM hub_demands WHERE demand_id=?""", (demand_id,)
            ).fetchone()
            listing = db.execute(
                """SELECT provider_user_id, category, status FROM hub_listings
                   WHERE listing_id=?""", (listing_id,)
            ).fetchone()
            if demand is None or demand["status"] != "open":
                raise KeyError("Open demand not found")
            if listing is None or listing["status"] != "active":
                raise KeyError("Active listing not found")
            if listing["provider_user_id"] != user_id:
                raise PermissionError("Only the listing owner can submit a quote")
            if demand["buyer_user_id"] == user_id:
                raise ValueError("A buyer cannot quote on their own demand")
            if demand["category"] != listing["category"]:
                raise ValueError("Listing category does not match the buyer demand")
            if demand["currency"] != payload.currency.upper():
                raise ValueError("Quote currency must match the buyer demand currency")
            if (
                demand["budget_amount"] is not None
                and payload.amount > demand["budget_amount"]
            ):
                raise ValueError("Quote amount exceeds the buyer's stated budget")
            quote_id = str(uuid4())
            try:
                db.execute(
                    """INSERT INTO hub_quotes
                       (quote_id, demand_id, listing_id, provider_user_id, buyer_user_id,
                        amount, currency, delivery_days, message)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (quote_id, demand_id, listing_id, user_id, demand["buyer_user_id"],
                     payload.amount, payload.currency.upper(), payload.delivery_days,
                     payload.message.strip()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("A quote already exists for this listing and demand") from exc
            row = db.execute(
                """SELECT quote_id, demand_id, listing_id, amount, currency,
                          delivery_days, message, status, created_at
                   FROM hub_quotes WHERE quote_id=?""", (quote_id,)
            ).fetchone()
        return dict(row)

    def my_quotes(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT q.quote_id, q.demand_id, q.listing_id, q.amount, q.currency,
                          q.delivery_days, q.message, q.status, q.created_at,
                          d.title AS demand_title, l.title AS listing_title
                   FROM hub_quotes q
                   JOIN hub_demands d ON d.demand_id=q.demand_id
                   JOIN hub_listings l ON l.listing_id=q.listing_id
                   WHERE q.provider_user_id=? OR q.buyer_user_id=?
                   ORDER BY q.created_at DESC""", (user_id, user_id)
            ).fetchall()
        return [dict(row) for row in rows]

    def accept_quote(self, quote_id: str, user_id: str) -> dict[str, Any]:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            quote = db.execute(
                """SELECT q.*, d.status AS demand_status
                   FROM hub_quotes q JOIN hub_demands d ON d.demand_id=q.demand_id
                   WHERE q.quote_id=?""", (quote_id,)
            ).fetchone()
            if quote is None:
                raise KeyError("Quote not found")
            if quote["buyer_user_id"] != user_id:
                raise PermissionError("Only the buyer who created the demand can accept this quote")
            if quote["status"] != "pending" or quote["demand_status"] != "open":
                raise ValueError("Quote is no longer available for acceptance")
            db.execute(
                "UPDATE hub_quotes SET status='accepted' WHERE quote_id=? AND status='pending'",
                (quote_id,),
            )
            db.execute(
                """UPDATE hub_quotes SET status='rejected'
                   WHERE demand_id=? AND quote_id<>? AND status='pending'""",
                (quote["demand_id"], quote_id),
            )
            db.execute(
                "UPDATE hub_demands SET status='awarded' WHERE demand_id=? AND status='open'",
                (quote["demand_id"],),
            )
            order_id = str(uuid4())
            db.execute(
                """INSERT INTO hub_orders
                   (order_id, quote_id, demand_id, listing_id, buyer_user_id,
                    provider_user_id, agreed_amount, currency, delivery_days)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (order_id, quote_id, quote["demand_id"], quote["listing_id"],
                 quote["buyer_user_id"], quote["provider_user_id"], quote["amount"],
                 quote["currency"], quote["delivery_days"]),
            )
            row = db.execute(
                """SELECT order_id, quote_id, demand_id, listing_id, buyer_user_id,
                          provider_user_id, agreed_amount, currency, delivery_days,
                          status, payment_status, created_at
                   FROM hub_orders WHERE order_id=?""", (order_id,)
            ).fetchone()
        return dict(row)


    def _order_for_participant(self, db: sqlite3.Connection, order_id: str, user_id: str):
        row = db.execute("SELECT * FROM hub_orders WHERE order_id=?", (order_id,)).fetchone()
        if row is None:
            raise KeyError("Order not found")
        if user_id not in (row["buyer_user_id"], row["provider_user_id"]):
            raise PermissionError("Only order participants can access this order")
        return row

    def order_participants(self, order_id: str):
        with self._connect() as db:
            row = db.execute(
                "SELECT buyer_user_id,provider_user_id FROM hub_orders WHERE order_id=?",
                (order_id,),
            ).fetchone()
        if row is None:
            raise KeyError("Order not found")
        return dict(row)

    def update_order_status(self, order_id: str, user_id: str, next_status: str):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            order = self._order_for_participant(db, order_id, user_id)
            if order["status"] == "disputed":
                raise ValueError("A disputed order cannot change status until the dispute is resolved")
            allowed = {
                ("accepted", "in_progress"): order["provider_user_id"],
                ("in_progress", "delivered"): order["provider_user_id"],
                ("delivered", "completed"): order["buyer_user_id"],
            }
            expected_actor = allowed.get((order["status"], next_status))
            if expected_actor is None or expected_actor != user_id:
                raise PermissionError("This account cannot perform the requested order transition")
            db.execute("UPDATE hub_orders SET status=? WHERE order_id=?",
                       (next_status, order_id))
            updated = db.execute("SELECT * FROM hub_orders WHERE order_id=?", (order_id,)).fetchone()
        return dict(updated)

    def add_order_message(self, order_id: str, user_id: str, message: str):
        with self._connect() as db:
            self._order_for_participant(db, order_id, user_id)
            message_id = str(uuid4())
            db.execute(
                "INSERT INTO hub_order_messages(message_id,order_id,sender_user_id,message) VALUES (?,?,?,?)",
                (message_id, order_id, user_id, message.strip()),
            )
            row = db.execute("SELECT * FROM hub_order_messages WHERE message_id=?",
                             (message_id,)).fetchone()
        return dict(row)

    def order_messages(self, order_id: str, user_id: str):
        with self._connect() as db:
            self._order_for_participant(db, order_id, user_id)
            return [dict(row) for row in db.execute(
                "SELECT * FROM hub_order_messages WHERE order_id=? ORDER BY created_at,message_id",
                (order_id,),
            ).fetchall()]

    def open_dispute(self, order_id: str, user_id: str, reason: str, description: str):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            order = self._order_for_participant(db, order_id, user_id)
            if order["status"] in ("completed", "dispute_resolved"):
                raise ValueError("A completed order cannot be disputed through this workflow")
            if order["status"] == "disputed":
                raise ValueError("This order already has an open dispute")
            dispute_id = str(uuid4())
            try:
                db.execute(
                    """INSERT INTO hub_order_disputes
                       (dispute_id,order_id,opened_by_user_id,reason,description)
                       VALUES (?,?,?,?,?)""",
                    (dispute_id, order_id, user_id, reason.strip(), description.strip()),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("A dispute already exists for this order") from exc
            db.execute("UPDATE hub_orders SET status='disputed' WHERE order_id=?", (order_id,))
            row = db.execute("SELECT * FROM hub_order_disputes WHERE dispute_id=?",
                             (dispute_id,)).fetchone()
        return dict(row)


    def ingest_payment_event(self, provider: str, event_id: str, event_type: str,
                             order_id: str, amount_minor: int, currency: str,
                             payload_sha256: str):
        if provider != "sandbox":
            raise ValueError("Only the explicitly named sandbox provider is enabled")
        if event_type not in ("payment.succeeded", "payment.refunded"):
            raise ValueError("Unsupported sandbox payment event type")
        if amount_minor <= 0 or len(currency) != 3 or not currency.isascii() or not currency.isalpha():
            raise ValueError("Invalid payment amount or currency")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            duplicate = db.execute(
                "SELECT event_record_id,payload_sha256 FROM hub_payment_events WHERE provider=? AND provider_event_id=?",
                (provider, event_id),
            ).fetchone()
            if duplicate:
                if duplicate["payload_sha256"] != payload_sha256:
                    raise ValueError("Provider event ID was reused with a different payload")
                return {"accepted": True, "duplicate": True, "provider_event_id": event_id}
            order = db.execute("SELECT * FROM hub_orders WHERE order_id=?", (order_id,)).fetchone()
            if order is None:
                raise KeyError("Order not found")
            if order["currency"].upper() != currency.upper():
                raise ValueError("Webhook currency does not match the order currency")
            exponent = _currency_exponent(currency)
            scale = Decimal(10) ** exponent
            expected_minor = int((Decimal(str(order["agreed_amount"])) * scale).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            ))
            if amount_minor != expected_minor:
                raise ValueError("Webhook amount does not match the agreed order amount")
            rate = int(os.environ.get("WORLDCORE_PLATFORM_FEE_BPS", "500"))
            if not 0 <= rate <= 2000:
                raise ValueError("Platform fee configuration is outside the permitted range")
            if event_type == "payment.succeeded":
                if order["payment_status"] not in ("not_integrated", "pending"):
                    raise ValueError("Order is not awaiting a payment capture")
                fee_minor = (amount_minor * rate + 5000) // 10000
                gross_minor, net_minor = amount_minor, amount_minor - fee_minor
                payment_status = "paid"
                entry_type = "capture"
            else:
                if order["payment_status"] != "paid":
                    raise ValueError("Only a captured order can be refunded")
                capture = db.execute(
                    "SELECT gross_minor,fee_minor,net_minor FROM hub_financial_ledger "
                    "WHERE order_id=? AND entry_type='capture' ORDER BY created_at LIMIT 1",
                    (order_id,),
                ).fetchone()
                if capture is None or amount_minor != capture["gross_minor"]:
                    raise ValueError("Only a full refund of the captured amount is supported")
                gross_minor, fee_minor, net_minor = (
                    -capture["gross_minor"], -capture["fee_minor"], -capture["net_minor"]
                )
                payment_status = "refunded"
                entry_type = "refund"
            db.execute(
                """INSERT INTO hub_payment_events
                   (event_record_id,provider,provider_event_id,event_type,order_id,
                    amount_minor,currency,payload_sha256)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (str(uuid4()), provider, event_id, event_type, order_id,
                 amount_minor, currency.upper(), payload_sha256),
            )
            db.execute(
                """INSERT INTO hub_financial_ledger
                   (entry_id,provider,provider_event_id,order_id,buyer_user_id,
                    provider_user_id,entry_type,gross_minor,fee_minor,net_minor,currency)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (str(uuid4()), provider, event_id, order_id, order["buyer_user_id"],
                 order["provider_user_id"], entry_type, gross_minor, fee_minor,
                 net_minor, currency.upper()),
            )
            db.execute("UPDATE hub_orders SET payment_status=? WHERE order_id=?",
                       (payment_status, order_id))
        return {"accepted": True, "duplicate": False, "provider_event_id": event_id,
                "order_id": order_id, "payment_status": payment_status,
                "entry_type": entry_type}

    def my_revenue_ledger(self, user_id: str):
        with self._connect() as db:
            rows = db.execute(
                """SELECT entry_id,order_id,entry_type,gross_minor,fee_minor,net_minor,
                          currency,created_at
                   FROM hub_financial_ledger
                   WHERE buyer_user_id=? OR provider_user_id=?
                   ORDER BY created_at DESC""",
                (user_id, user_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def my_revenue_summary(self, user_id: str):
        with self._connect() as db:
            rows = db.execute(
                """SELECT currency,
                          SUM(CASE WHEN provider_user_id=? THEN gross_minor ELSE 0 END) AS provider_gross_minor,
                          SUM(CASE WHEN provider_user_id=? THEN fee_minor ELSE 0 END) AS platform_fee_minor,
                          SUM(CASE WHEN provider_user_id=? THEN net_minor ELSE 0 END) AS provider_net_minor,
                          SUM(CASE WHEN buyer_user_id=? THEN gross_minor ELSE 0 END) AS buyer_spend_minor,
                          SUM(CASE WHEN entry_type='capture' AND provider_user_id=? THEN 1 ELSE 0 END) AS provider_capture_count,
                          SUM(CASE WHEN entry_type='refund' AND provider_user_id=? THEN 1 ELSE 0 END) AS provider_refund_count
                   FROM hub_financial_ledger
                   WHERE buyer_user_id=? OR provider_user_id=?
                   GROUP BY currency ORDER BY currency""",
                (user_id,user_id,user_id,user_id,user_id,user_id,user_id,user_id),
            ).fetchall()
        return {
            "items": [dict(row) for row in rows],
            "mode": "sandbox_events_only",
            "production_payments_enabled": False,
            "payouts_enabled": False,
            "currency_conversion": False,
        }

    def review_disputes(self):
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT d.dispute_id,d.order_id,d.opened_by_user_id,d.reason,
                          d.description,d.status,d.created_at,o.buyer_user_id,
                          o.provider_user_id,o.agreed_amount,o.currency,o.status AS order_status
                   FROM hub_order_disputes d JOIN hub_orders o ON o.order_id=d.order_id
                   WHERE d.status='open' ORDER BY d.created_at LIMIT 100"""
            ).fetchall()]

    def my_disputes(self, user_id: str):
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                """SELECT d.*,o.buyer_user_id,o.provider_user_id,o.status AS order_status
                   FROM hub_order_disputes d JOIN hub_orders o ON o.order_id=d.order_id
                   WHERE o.buyer_user_id=? OR o.provider_user_id=?
                   ORDER BY d.created_at DESC""",
                (user_id, user_id),
            ).fetchall()]

    def resolve_dispute(self, dispute_id: str, reviewer_id: str, decision: str, note: str):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            dispute = db.execute(
                "SELECT * FROM hub_order_disputes WHERE dispute_id=? AND status='open'",
                (dispute_id,),
            ).fetchone()
            if dispute is None:
                raise KeyError("Open dispute not found")
            order = db.execute(
                "SELECT buyer_user_id,provider_user_id FROM hub_orders WHERE order_id=?",
                (dispute["order_id"],),
            ).fetchone()
            if order is not None and reviewer_id in (order["buyer_user_id"], order["provider_user_id"]):
                raise PermissionError("Order participants cannot resolve their own dispute")
            db.execute(
                """UPDATE hub_order_disputes SET status='resolved',resolution=?,
                   reviewer_user_id=?,resolution_note=?,resolved_at=CURRENT_TIMESTAMP
                   WHERE dispute_id=?""",
                (decision, reviewer_id, note.strip(), dispute_id),
            )
            db.execute("UPDATE hub_orders SET status='dispute_resolved' WHERE order_id=?",
                       (dispute["order_id"],))
            row = db.execute("SELECT * FROM hub_order_disputes WHERE dispute_id=?",
                             (dispute_id,)).fetchone()
        return dict(row)

    def my_orders(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT order_id, quote_id, demand_id, listing_id, buyer_user_id,
                          provider_user_id, agreed_amount, currency, delivery_days,
                          status, payment_status, created_at
                   FROM hub_orders WHERE buyer_user_id=? OR provider_user_id=?
                   ORDER BY created_at DESC""", (user_id, user_id)
            ).fetchall()
        return [dict(row) for row in rows]

    def my_interests(self, user_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT i.interest_id, i.demand_id, i.listing_id, i.status, i.created_at,
                          d.title AS demand_title, l.title AS listing_title
                   FROM hub_interests i
                   JOIN hub_demands d ON d.demand_id=i.demand_id
                   JOIN hub_listings l ON l.listing_id=i.listing_id
                   WHERE i.provider_user_id=? OR i.buyer_user_id=?
                   ORDER BY i.created_at DESC""", (user_id, user_id)
            ).fetchall()
        return [dict(row) for row in rows]


def _current_user(request: Request) -> dict[str, Any]:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Account bearer session required")
    user = request.app.state.auth_service.authenticate(token.strip())
    if user is None:
        raise HTTPException(status_code=401, detail="Account session is invalid or expired")
    return user


@router.post("/listings", status_code=201)
def create_listing(payload: ListingCreate, request: Request):
    user = _current_user(request)
    return request.app.state.hub_marketplace.create_listing(str(user["user_id"]), payload)


@router.get("/listings")
def browse_listings(
    request: Request,
    category: str | None = Query(default=None, min_length=2, max_length=40),
    limit: int = Query(default=50, ge=1, le=100),
):
    _current_user(request)
    return {"items": request.app.state.hub_marketplace.list_listings(category, limit)}


@router.get("/my/listings")
def my_listings(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_listings(str(user["user_id"]))}


@router.post("/demands", status_code=201)
def create_demand(payload: DemandCreate, request: Request):
    user = _current_user(request)
    return request.app.state.hub_marketplace.create_demand(str(user["user_id"]), payload)


@router.get("/demands")
def browse_demands(
    request: Request,
    category: str | None = Query(default=None, min_length=2, max_length=40),
    limit: int = Query(default=50, ge=1, le=100),
):
    _current_user(request)
    return {"items": request.app.state.hub_marketplace.list_demands(category, limit)}


@router.get("/my/demands")
def my_demands(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_demands(str(user["user_id"]))}


@router.get("/demands/{demand_id}/matches")
def demand_matches(demand_id: str, request: Request):
    _current_user(request)
    try:
        return {"items": request.app.state.hub_marketplace.matches(demand_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/demands/{demand_id}/interests", status_code=201)
def express_interest(demand_id: str, listing_id: str, request: Request):
    user = _current_user(request)
    try:
        return request.app.state.hub_marketplace.express_interest(
            demand_id, listing_id, str(user["user_id"])
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/my/interests")
def my_interests(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_interests(str(user["user_id"]))}


@router.post("/demands/{demand_id}/quotes", status_code=201)
def create_quote(demand_id: str, listing_id: str, payload: QuoteCreate, request: Request):
    user = _current_user(request)
    try:
        return request.app.state.hub_marketplace.create_quote(
            demand_id, listing_id, str(user["user_id"]), payload
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/my/quotes")
def my_quotes(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_quotes(str(user["user_id"]))}


@router.post("/quotes/{quote_id}/accept", status_code=201)
def accept_quote(quote_id: str, request: Request):
    user = _current_user(request)
    try:
        return request.app.state.hub_marketplace.accept_quote(
            quote_id, str(user["user_id"])
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/my/orders")
def my_orders(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_orders(str(user["user_id"]))}

@router.post("/orders/{order_id}/status")
def update_order_status(order_id: str, payload: OrderStatusUpdate, request: Request):
    user = _current_user(request)
    try:
        result = request.app.state.hub_marketplace.update_order_status(
            order_id, str(user["user_id"]), payload.status
        )
        other_party = result["provider_user_id"] if result["buyer_user_id"] == str(user["user_id"]) else result["buyer_user_id"]
        request.app.state.earning_store.create_notification(
            other_party, "marketplace_order", "Marketplace order updated",
            f"Order status changed to {result['status']}.", "order", order_id,
        )
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

@router.get("/orders/{order_id}/messages")
def get_order_messages(order_id: str, request: Request):
    user = _current_user(request)
    try:
        return {"items": request.app.state.hub_marketplace.order_messages(
            order_id, str(user["user_id"])
        )}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

@router.post("/orders/{order_id}/messages", status_code=201)
def create_order_message(order_id: str, payload: OrderMessageCreate, request: Request):
    user = _current_user(request)
    try:
        result = request.app.state.hub_marketplace.add_order_message(
            order_id, str(user["user_id"]), payload.message
        )
        participants = request.app.state.hub_marketplace.order_participants(order_id)
        other_party = participants["provider_user_id"] if participants["buyer_user_id"] == str(user["user_id"]) else participants["buyer_user_id"]
        request.app.state.earning_store.create_notification(
            other_party, "marketplace_message", "New order message",
            "Your order participant sent a new message.", "order", order_id,
        )
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

@router.post("/orders/{order_id}/disputes", status_code=201)
def create_order_dispute(order_id: str, payload: OrderDisputeCreate, request: Request):
    user = _current_user(request)
    try:
        result = request.app.state.hub_marketplace.open_dispute(
            order_id, str(user["user_id"]), payload.reason, payload.description
        )
        participants = request.app.state.hub_marketplace.order_participants(order_id)
        other_party = participants["provider_user_id"] if participants["buyer_user_id"] == str(user["user_id"]) else participants["buyer_user_id"]
        request.app.state.earning_store.create_notification(
            other_party, "marketplace_dispute", "Marketplace dispute opened",
            "A dispute was opened for an order you participate in.", "dispute", result["dispute_id"],
        )
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

@router.get("/my/disputes")
def my_disputes(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_disputes(str(user["user_id"]))}

@router.post("/payments/webhooks/{provider}")
async def payment_webhook(provider: str, request: Request,
                          x_worldcore_signature: str | None = Header(default=None)):
    secret = os.environ.get("WORLDCORE_SANDBOX_WEBHOOK_SECRET", "")
    if provider != "sandbox" or not secret:
        raise HTTPException(status_code=503, detail="Sandbox payment webhook is not configured")
    raw = await request.body()
    if len(raw) > 65536:
        raise HTTPException(status_code=413, detail="Webhook payload is too large")
    supplied = (x_worldcore_signature or "").removeprefix("sha256=").strip().lower()
    expected = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    try:
        payload = json.loads(raw)
        event_id = str(payload["id"])
        event_type = str(payload["type"])
        data = payload["data"]
        order_id = str(data["order_id"])
        raw_amount = data["amount_minor"]
        if isinstance(raw_amount, bool) or not isinstance(raw_amount, int):
            raise ValueError("amount_minor must be an integer")
        amount_minor = raw_amount
        currency = str(data["currency"]).upper()
        if not event_id or not order_id or amount_minor <= 0:
            raise ValueError("Missing or invalid event fields")
        return request.app.state.hub_marketplace.ingest_payment_event(
            provider, event_id, event_type, order_id, amount_minor, currency,
            hashlib.sha256(raw).hexdigest()
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.get("/my/revenue-summary")
def my_revenue_summary(request: Request):
    user = _current_user(request)
    return request.app.state.hub_marketplace.my_revenue_summary(str(user["user_id"]))

@router.get("/my/revenue-ledger")
def my_revenue_ledger(request: Request):
    user = _current_user(request)
    return {"items": request.app.state.hub_marketplace.my_revenue_ledger(str(user["user_id"])),
            "mode": "sandbox_webhook_events_only",
            "production_payments_enabled": False}


@router.get("/review/disputes")
def review_marketplace_disputes(request: Request):
    user = _current_user(request)
    user_id = str(user["user_id"])
    reviewers = {item.strip() for item in os.environ.get(
        "WORLDCORE_MARKETPLACE_REVIEWER_IDS", ""
    ).split(",") if item.strip()}
    if not reviewers or user_id not in reviewers:
        raise HTTPException(status_code=403, detail="This account is not authorized to review marketplace disputes")
    return {"items": request.app.state.hub_marketplace.review_disputes()}

@router.post("/disputes/{dispute_id}/decision")
def decide_order_dispute(dispute_id: str, payload: DisputeDecision, request: Request):
    user = _current_user(request)
    reviewers = {item.strip() for item in os.environ.get(
        "WORLDCORE_MARKETPLACE_REVIEWER_IDS", ""
    ).split(",") if item.strip()}
    user_id = str(user["user_id"])
    if not reviewers or user_id not in reviewers:
        raise HTTPException(status_code=403, detail="This account is not authorized to resolve marketplace disputes")
    try:
        result = request.app.state.hub_marketplace.resolve_dispute(
            dispute_id, user_id, payload.decision, payload.note
        )
        participants = request.app.state.hub_marketplace.order_participants(result["order_id"])
        for recipient in {participants["buyer_user_id"], participants["provider_user_id"]}:
            request.app.state.earning_store.create_notification(
                recipient, "marketplace_dispute_resolved", "Marketplace dispute resolved",
                "The reviewer recorded a decision for your order dispute.",
                "dispute", dispute_id,
            )
        return result
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

