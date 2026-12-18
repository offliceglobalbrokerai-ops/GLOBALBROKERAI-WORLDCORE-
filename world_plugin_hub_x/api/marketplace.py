"""Authenticated, local-first service marketplace pilot.

This module connects real buyer demand with provider listings. It does not process
payments, escrow funds, verify providers, or guarantee transactions.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

router = APIRouter(prefix="/hub", tags=["world-plugin-hub"])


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


class MarketplaceStore:
    """SQLite persistence for listings, buyer demand and provider interest."""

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
