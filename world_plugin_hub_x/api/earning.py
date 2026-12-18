"""WORLD EARNING ENGINE: authenticated opportunity, learning and business primitives."""
from __future__ import annotations
import os
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Query, Request
from world_plugin_hub_x.api.marketplace import _currency_exponent
from pydantic import BaseModel, Field

router = APIRouter(prefix="/hub/earning", tags=["world-earning"])

class OpportunityCreate(BaseModel):
    title: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=10, max_length=5000)
    category: str = Field(min_length=2, max_length=60)
    country_code: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    language: str = Field(default="en", min_length=2, max_length=12, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
    budget_amount: float | None = Field(default=None, gt=0)
    currency: str = Field(default="EUR", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")

class SkillEvidenceCreate(BaseModel):
    skill_name: str = Field(min_length=2, max_length=100)
    evidence_type: str = Field(pattern="^(portfolio|assessment|certificate|project)$")
    evidence_url: str | None = Field(default=None, max_length=1000)
    description: str = Field(default="", max_length=2000)

class MicrobusinessCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=60)
    description: str = Field(min_length=10, max_length=3000)
    country_code: str = Field(min_length=2, max_length=2)
    currency: str = Field(default="EUR", min_length=3, max_length=3)

class EarningStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS hub_opportunity_signals (
                    opportunity_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL,
                    title TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
                    country_code TEXT NOT NULL, language TEXT NOT NULL, budget_amount REAL,
                    currency TEXT NOT NULL, source_type TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_opportunity_search
                    ON hub_opportunity_signals(status, country_code, category);
                CREATE TABLE IF NOT EXISTS hub_skill_evidence (
                    evidence_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    skill_name TEXT NOT NULL, evidence_type TEXT NOT NULL,
                    evidence_url TEXT, description TEXT NOT NULL,
                    verification_status TEXT NOT NULL DEFAULT 'unverified',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_skill_user ON hub_skill_evidence(user_id);
                CREATE TABLE IF NOT EXISTS hub_microbusinesses (
                    business_id TEXT PRIMARY KEY, owner_user_id TEXT NOT NULL,
                    name TEXT NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL,
                    country_code TEXT NOT NULL, currency TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_business_owner ON hub_microbusinesses(owner_user_id);
            """)

    def connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def create_opportunity(self, user_id, p):
        oid = str(uuid4())
        with self.connect() as db:
            db.execute("""INSERT INTO hub_opportunity_signals
                (opportunity_id,owner_user_id,title,description,category,country_code,
                 language,budget_amount,currency,source_type,status)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (oid,user_id,p.title.strip(),p.description.strip(),p.category.lower(),
                 p.country_code.upper(),p.language.lower(),p.budget_amount,
                 p.currency.upper(),"user_demand","pending_review"))
            row = db.execute("SELECT * FROM hub_opportunity_signals WHERE opportunity_id=?", (oid,)).fetchone()
        return dict(row)

    def opportunities(self, country_code, category, limit):
        sql = "SELECT * FROM hub_opportunity_signals WHERE status='open'"
        args = []
        if country_code:
            sql += " AND country_code=?"; args.append(country_code.upper())
        if category:
            sql += " AND category=?"; args.append(category.lower())
        sql += " ORDER BY created_at DESC LIMIT ?"; args.append(limit)
        with self.connect() as db:
            return [dict(r) for r in db.execute(sql, args).fetchall()]

    def own_opportunities(self, user_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT opportunity_id,title,category,country_code,language,budget_amount,currency,status,created_at "
                "FROM hub_opportunity_signals WHERE owner_user_id=? ORDER BY created_at DESC LIMIT 100",
                (user_id,),
            ).fetchall()]

    def withdraw_opportunity(self, user_id, opportunity_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT opportunity_id,status FROM hub_opportunity_signals "
                "WHERE opportunity_id=? AND owner_user_id=?",
                (opportunity_id, user_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Owned opportunity not found")
            if row["status"] not in {"pending_review", "open"}:
                raise HTTPException(status_code=409, detail="This opportunity cannot be withdrawn in its current state")
            db.execute(
                "UPDATE hub_opportunity_signals SET status='withdrawn' WHERE opportunity_id=? AND owner_user_id=?",
                (opportunity_id, user_id),
            )
        return {"opportunity_id": opportunity_id, "status": "withdrawn"}

    def add_evidence(self, user_id, p):
        eid = str(uuid4())
        with self.connect() as db:
            db.execute("""INSERT INTO hub_skill_evidence
                (evidence_id,user_id,skill_name,evidence_type,evidence_url,description)
                VALUES (?,?,?,?,?,?)""",
                (eid,user_id,p.skill_name.strip(),p.evidence_type,p.evidence_url,p.description.strip()))
            row = db.execute("SELECT * FROM hub_skill_evidence WHERE evidence_id=?", (eid,)).fetchone()
        return dict(row)

    def evidence(self, user_id):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM hub_skill_evidence WHERE user_id=? ORDER BY created_at DESC",
                (user_id,)).fetchall()]

    def create_business(self, user_id, p):
        bid = str(uuid4())
        with self.connect() as db:
            db.execute("""INSERT INTO hub_microbusinesses
                (business_id,owner_user_id,name,category,description,country_code,currency)
                VALUES (?,?,?,?,?,?,?)""",
                (bid,user_id,p.name.strip(),p.category.lower(),p.description.strip(),
                 p.country_code.upper(),p.currency.upper()))
            row = db.execute("SELECT * FROM hub_microbusinesses WHERE business_id=?", (bid,)).fetchone()
        return dict(row)

    def update_business(self, user_id, business_id, p):
        with self.connect() as db:
            row = db.execute(
                "SELECT status FROM hub_microbusinesses WHERE business_id=? AND owner_user_id=?",
                (business_id, user_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Owned microbusiness not found")
            if row["status"] != "draft":
                raise HTTPException(status_code=409, detail="Only draft microbusinesses can be edited")
            db.execute(
                """UPDATE hub_microbusinesses
                   SET name=?,category=?,description=?,country_code=?,currency=?
                   WHERE business_id=? AND owner_user_id=? AND status='draft'""",
                (p.name.strip(), p.category.lower(), p.description.strip(),
                 p.country_code.upper(), p.currency.upper(), business_id, user_id),
            )
            updated = db.execute(
                "SELECT * FROM hub_microbusinesses WHERE business_id=? AND owner_user_id=?",
                (business_id, user_id),
            ).fetchone()
        return dict(updated)

    def public_business_directory(self, country_code, category, limit):
        sql = (
            "SELECT business_id,name,category,description,country_code,currency,created_at,'approved' AS status "
            "FROM hub_microbusinesses WHERE status='approved'"
        )
        params = []
        if country_code:
            sql += " AND country_code=?"; params.append(country_code.upper())
        if category:
            sql += " AND category=?"; params.append(category.lower())
        sql += " ORDER BY created_at DESC LIMIT ?"; params.append(limit)
        with self.connect() as db:
            return [dict(row) for row in db.execute(sql, params).fetchall()]

    def businesses(self, user_id):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM hub_microbusinesses WHERE owner_user_id=? ORDER BY created_at DESC",
                (user_id,)).fetchall()]

    def dashboard(self, user_id):
        with self.connect() as db:
            skills = db.execute("SELECT COUNT(*) FROM hub_skill_evidence WHERE user_id=?", (user_id,)).fetchone()[0]
            businesses = db.execute("SELECT COUNT(*) FROM hub_microbusinesses WHERE owner_user_id=?", (user_id,)).fetchone()[0]
            opportunities = db.execute("SELECT COUNT(*) FROM hub_opportunity_signals WHERE owner_user_id=? AND status='open'", (user_id,)).fetchone()[0]
            pending_opportunities = db.execute("SELECT COUNT(*) FROM hub_opportunity_signals WHERE owner_user_id=? AND status='pending_review'", (user_id,)).fetchone()[0]
        return {"skill_evidence_count": skills, "microbusiness_count": businesses,
                "published_opportunity_count": opportunities,
                "pending_opportunity_review_count": pending_opportunities,
                "income_guaranteed": False}

def current_user(request: Request):
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Account bearer session required")
    user = request.app.state.auth_service.authenticate(token.strip())
    if user is None:
        raise HTTPException(status_code=401, detail="Account session is invalid or expired")
    return user

@router.get("/health")
def earning_health():
    return {"module": "WORLD EARNING ENGINE", "status": "available", "mode": "foundation"}

@router.post("/opportunities", status_code=201)
def create_opportunity(payload: OpportunityCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.create_opportunity(str(user["user_id"]), payload)

@router.get("/opportunities")
def list_opportunities(request: Request,
    country_code: str | None = Query(default=None, min_length=2, max_length=2),
    category: str | None = Query(default=None, min_length=2, max_length=60),
    limit: int = Query(default=50, ge=1, le=100)):
    current_user(request)
    return {"items": request.app.state.earning_store.opportunities(country_code, category, limit)}

@router.get("/opportunities/me")
def my_opportunities(request: Request):
    user = current_user(request)
    return {"items": request.app.state.earning_store.own_opportunities(str(user["user_id"]))}

@router.post("/opportunities/{opportunity_id}/withdraw")
def withdraw_opportunity(opportunity_id: str, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.withdraw_opportunity(str(user["user_id"]), opportunity_id)

@router.post("/skills/evidence", status_code=201)
def add_skill_evidence(payload: SkillEvidenceCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.add_evidence(str(user["user_id"]), payload)

@router.get("/skills/me")
def my_skill_evidence(request: Request):
    user = current_user(request)
    return {"items": request.app.state.earning_store.evidence(str(user["user_id"]))}

@router.get("/microbusinesses/public")
def public_microbusiness_directory(
    request: Request,
    country_code: str | None = Query(default=None, min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$"),
    category: str | None = Query(default=None, min_length=2, max_length=60),
    limit: int = Query(default=50, ge=1, le=100),
):
    return {
        "items": request.app.state.earning_store.public_business_directory(country_code, category, limit),
        "directory_only": True,
        "business_registration": False,
        "full_storefront": False,
    }

@router.post("/microbusinesses", status_code=201)
def create_microbusiness(payload: MicrobusinessCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.create_business(str(user["user_id"]), payload)

@router.put("/microbusinesses/{business_id}")
def update_microbusiness(business_id: str, payload: MicrobusinessCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.update_business(str(user["user_id"]), business_id, payload)

@router.get("/microbusinesses/me")
def my_microbusinesses(request: Request):
    user = current_user(request)
    return {"items": request.app.state.earning_store.businesses(str(user["user_id"]))}

@router.get("/dashboard")
def earning_dashboard(request: Request):
    user = current_user(request)
    return request.app.state.earning_store.dashboard(str(user["user_id"]))

@router.get("/fee-quote")
def fee_quote(amount: float = Query(gt=0, le=100000000),
              currency: str = Query(default="EUR", min_length=3, max_length=3)):
    # The fee rate is platform configuration, never a caller-controlled input.
    try:
        fee_rate_bps = int(os.environ.get("WORLDCORE_PLATFORM_FEE_BPS", "500"))
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Platform fee configuration is invalid") from exc
    if not 0 <= fee_rate_bps <= 2000:
        raise HTTPException(status_code=503, detail="Platform fee configuration is outside the permitted range")
    currency_code = currency.upper()
    try:
        exponent = _currency_exponent(currency_code)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    quantum = Decimal(1).scaleb(-exponent)
    gross = Decimal(str(amount)).quantize(quantum, rounding=ROUND_HALF_UP)
    fee = (gross * Decimal(fee_rate_bps) / Decimal(10000)).quantize(
        quantum, rounding=ROUND_HALF_UP
    )
    net = gross - fee
    return {"gross_amount": float(gross), "currency": currency_code,
            "currency_minor_unit_exponent": exponent,
            "platform_fee_rate_bps": fee_rate_bps, "platform_fee": float(fee),
            "provider_net_estimate": float(net),
            "is_payment": False, "requires_payment_provider": True,
            "configuration_source": "WORLDCORE_PLATFORM_FEE_BPS"}
