"""Small, local-first API foundation for WORLD PLUGIN HUB X.

This prototype deliberately does not process payments or execute plugins.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl, field_validator

APP_NAME = "WORLD PLUGIN HUB X"
DEFAULT_DB = Path(os.environ.get("WORLD_PLUGIN_HUB_DB", "./world_plugin_hub_x.sqlite3"))

MODULES = [
    {"id": "world-work", "name": "WORLD WORK", "category": "earn", "status": "planned"},
    {"id": "world-market", "name": "WORLD MARKET", "category": "commerce", "status": "planned"},
    {"id": "world-learn", "name": "WORLD LEARN", "category": "learning", "status": "planned"},
    {"id": "world-skills", "name": "WORLD SKILLS", "category": "learning", "status": "planned"},
    {"id": "world-plugin", "name": "WORLD PLUGIN", "category": "developer", "status": "planned"},
    {"id": "world-code", "name": "WORLD CODE", "category": "developer", "status": "planned"},
    {"id": "world-cloud", "name": "WORLD CLOUD", "category": "infrastructure", "status": "planned"},
    {"id": "world-server", "name": "WORLD SERVER", "category": "infrastructure", "status": "planned"},
    {"id": "world-vpn", "name": "WORLD VPN", "category": "security", "status": "planned"},
    {"id": "world-ai", "name": "WORLD AI", "category": "ai", "status": "planned"},
    {"id": "world-automation", "name": "WORLD AUTOMATION", "category": "business", "status": "planned"},
    {"id": "world-opportunity-radar", "name": "WORLD OPPORTUNITY RADAR", "category": "intelligence", "status": "planned"},
]


class OpportunityCreate(BaseModel):
    title: str = Field(min_length=5, max_length=140)
    description: str = Field(min_length=20, max_length=5000)
    category: Literal["design", "development", "writing", "translation", "marketing", "admin", "education", "other"]
    country_code: str = Field(min_length=2, max_length=2, description="ISO 3166-1 alpha-2")
    language: str = Field(default="en", min_length=2, max_length=12)
    budget_amount: float | None = Field(default=None, gt=0, le=1_000_000)
    currency: str = Field(default="EUR", min_length=3, max_length=3)
    buyer_contact_url: HttpUrl | None = None

    @field_validator("country_code", "currency")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.upper()


class Opportunity(BaseModel):
    id: str
    title: str
    description: str
    category: str
    country_code: str
    language: str
    budget_amount: float | None
    currency: str
    status: str
    created_at: str


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DEFAULT_DB)
    connection.row_factory = sqlite3.Row
    return connection


def _init_db() -> None:
    DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(_connect()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS opportunities (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                country_code TEXT NOT NULL,
                language TEXT NOT NULL,
                budget_amount REAL,
                currency TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL
            )
            """
        )
        db.commit()


app = FastAPI(
    title=APP_NAME,
    version="0.1.0",
    description=(
        "Local prototype for the WORLD PLUGIN HUB X catalogue and opportunity register. "
        "Not a production marketplace or payment processor."
    ),
)


@app.on_event("startup")
def startup() -> None:
    _init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "world-plugin-hub-x"}


@app.get("/v1/catalog/modules")
def catalog_modules() -> dict[str, object]:
    return {"items": MODULES, "count": len(MODULES)}


@app.post("/v1/opportunities", response_model=Opportunity, status_code=201)
def create_opportunity(payload: OpportunityCreate) -> Opportunity:
    opportunity_id = str(uuid4())
    created_at = datetime.now(timezone.utc).isoformat()
    with closing(_connect()) as db:
        db.execute(
            """
            INSERT INTO opportunities
            (id, title, description, category, country_code, language,
             budget_amount, currency, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
            """,
            (
                opportunity_id,
                payload.title.strip(),
                payload.description.strip(),
                payload.category,
                payload.country_code,
                payload.language,
                payload.budget_amount,
                payload.currency,
                created_at,
            ),
        )
        db.commit()
    return Opportunity(
        id=opportunity_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category,
        country_code=payload.country_code,
        language=payload.language,
        budget_amount=payload.budget_amount,
        currency=payload.currency,
        status="open",
        created_at=created_at,
    )


@app.get("/v1/opportunities")
def list_opportunities(
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    category: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=100),
) -> dict[str, object]:
    clauses: list[str] = ["status = 'open'"]
    params: list[object] = []
    if country_code:
        clauses.append("country_code = ?")
        params.append(country_code.upper())
    if category:
        clauses.append("category = ?")
        params.append(category)
    params.append(limit)
    sql = (
        "SELECT id, title, description, category, country_code, language, "
        "budget_amount, currency, status, created_at FROM opportunities WHERE "
        + " AND ".join(clauses)
        + " ORDER BY created_at DESC LIMIT ?"
    )
    with closing(_connect()) as db:
        rows = db.execute(sql, params).fetchall()
    return {"items": [dict(row) for row in rows], "count": len(rows)}
