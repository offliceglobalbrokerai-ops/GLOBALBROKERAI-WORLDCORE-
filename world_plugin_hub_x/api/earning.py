"""WORLD EARNING ENGINE: authenticated opportunity, learning and business primitives."""
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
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

class OpportunityReportCreate(BaseModel):
    reason: str = Field(pattern="^(spam|misleading|fraud|inappropriate|other)$")
    description: str = Field(min_length=10, max_length=2000)

class BusinessInquiryCreate(BaseModel):
    message: str = Field(min_length=10, max_length=4000)

class BusinessInquiryReply(BaseModel):
    message: str = Field(min_length=2, max_length=4000)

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
                CREATE TABLE IF NOT EXISTS hub_microbusiness_inquiries (
                    inquiry_id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL, sender_user_id TEXT NOT NULL,
                    message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
                    reply TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    replied_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_hub_business_inquiries_owner
                    ON hub_microbusiness_inquiries(owner_user_id,status,created_at);
                CREATE INDEX IF NOT EXISTS idx_hub_business_inquiries_sender
                    ON hub_microbusiness_inquiries(sender_user_id,created_at);
                CREATE TABLE IF NOT EXISTS hub_opportunity_reports (
                    report_id TEXT PRIMARY KEY, opportunity_id TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL, reporter_user_id TEXT NOT NULL,
                    reason TEXT NOT NULL, description TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending_review',
                    reviewer_user_id TEXT, review_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TEXT,
                    UNIQUE(opportunity_id,reporter_user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_hub_opportunity_reports_review
                    ON hub_opportunity_reports(status,created_at);
                CREATE TABLE IF NOT EXISTS hub_user_notifications (
                    notification_id TEXT PRIMARY KEY, user_id TEXT NOT NULL,
                    notification_type TEXT NOT NULL, title TEXT NOT NULL,
                    message TEXT NOT NULL, entity_type TEXT NOT NULL DEFAULT '',
                    entity_id TEXT NOT NULL DEFAULT '', read_at TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_hub_notifications_user
                    ON hub_user_notifications(user_id,read_at,created_at);
            """)

    def connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def report_opportunity(self, reporter_user_id, opportunity_id, reason, description):
        report_id = str(uuid4())
        with self.connect() as db:
            opportunity = db.execute(
                "SELECT owner_user_id FROM hub_opportunity_signals WHERE opportunity_id=? AND status='open'",
                (opportunity_id,),
            ).fetchone()
            if opportunity is None:
                raise HTTPException(status_code=404, detail="Open opportunity not found")
            if opportunity["owner_user_id"] == reporter_user_id:
                raise HTTPException(status_code=409, detail="Opportunity owners cannot report their own listing")
            try:
                db.execute(
                    """INSERT INTO hub_opportunity_reports
                       (report_id,opportunity_id,owner_user_id,reporter_user_id,reason,description)
                       VALUES (?,?,?,?,?,?)""",
                    (report_id, opportunity_id, opportunity["owner_user_id"],
                     reporter_user_id, reason, description.strip()),
                )
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=409, detail="You have already reported this opportunity") from exc
        return {"report_id": report_id, "opportunity_id": opportunity_id, "status": "pending_review"}

    def create_notification(self, user_id, notification_type, title, message, entity_type="", entity_id=""):
        notification_id = str(uuid4())
        with self.connect() as db:
            db.execute(
                """INSERT INTO hub_user_notifications
                   (notification_id,user_id,notification_type,title,message,entity_type,entity_id)
                   VALUES (?,?,?,?,?,?,?)""",
                (notification_id, user_id, notification_type, title, message, entity_type, entity_id),
            )
        return notification_id

    def list_notifications(self, user_id, unread_only=False, limit=50):
        sql = "SELECT * FROM hub_user_notifications WHERE user_id=?"
        params = [user_id]
        if unread_only:
            sql += " AND read_at IS NULL"
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self.connect() as db:
            rows = db.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def count_unread_notifications(self, user_id):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM hub_user_notifications WHERE user_id=? AND read_at IS NULL",
                (user_id,),
            ).fetchone()[0]

    def mark_notification_read(self, user_id, notification_id):
        with self.connect() as db:
            cur = db.execute(
                """UPDATE hub_user_notifications SET read_at=CURRENT_TIMESTAMP
                   WHERE notification_id=? AND user_id=? AND read_at IS NULL""",
                (notification_id, user_id),
            )
            if cur.rowcount != 1:
                exists = db.execute(
                    "SELECT 1 FROM hub_user_notifications WHERE notification_id=? AND user_id=?",
                    (notification_id, user_id),
                ).fetchone()
                if exists is None:
                    raise HTTPException(status_code=404, detail="Notification not found")
        return {"notification_id": notification_id, "read": True}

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

    def create_business_inquiry(self, sender_user_id, business_id, message):
        inquiry_id = str(uuid4())
        with self.connect() as db:
            business = db.execute(
                "SELECT owner_user_id FROM hub_microbusinesses WHERE business_id=? AND status='approved'",
                (business_id,),
            ).fetchone()
            if business is None:
                raise HTTPException(status_code=404, detail="Approved public business not found")
            if business["owner_user_id"] == sender_user_id:
                raise HTTPException(status_code=409, detail="Business owners cannot inquire about their own listing")
            db.execute(
                """INSERT INTO hub_microbusiness_inquiries
                   (inquiry_id,business_id,owner_user_id,sender_user_id,message)
                   VALUES (?,?,?,?,?)""",
                (inquiry_id, business_id, business["owner_user_id"], sender_user_id, message.strip()),
            )
        self.create_notification(
            business["owner_user_id"], "business_inquiry", "New business inquiry",
            "A customer sent an inquiry to your approved business listing.",
            "business_inquiry", inquiry_id,
        )
        return {"inquiry_id": inquiry_id, "business_id": business_id, "status": "open"}

    def business_inquiries(self, owner_user_id):
        with self.connect() as db:
            rows = db.execute(
                """SELECT i.inquiry_id,i.business_id,b.name AS business_name,
                          i.sender_user_id,i.message,i.status,i.reply,i.created_at,i.replied_at
                   FROM hub_microbusiness_inquiries i
                   JOIN hub_microbusinesses b ON b.business_id=i.business_id
                   WHERE i.owner_user_id=? ORDER BY i.created_at DESC LIMIT 100""",
                (owner_user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def sent_business_inquiries(self, sender_user_id):
        with self.connect() as db:
            rows = db.execute(
                """SELECT i.inquiry_id,i.business_id,b.name AS business_name,
                          i.message,i.status,i.reply,i.created_at,i.replied_at
                   FROM hub_microbusiness_inquiries i
                   JOIN hub_microbusinesses b ON b.business_id=i.business_id
                   WHERE i.sender_user_id=? ORDER BY i.created_at DESC LIMIT 100""",
                (sender_user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def reply_business_inquiry(self, owner_user_id, inquiry_id, message):
        with self.connect() as db:
            row = db.execute(
                "SELECT inquiry_id,sender_user_id FROM hub_microbusiness_inquiries "
                "WHERE inquiry_id=? AND owner_user_id=? AND status='open'",
                (inquiry_id, owner_user_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Open inquiry owned by this account not found")
            cur = db.execute(
                """UPDATE hub_microbusiness_inquiries SET reply=?,status='replied',
                   replied_at=CURRENT_TIMESTAMP
                   WHERE inquiry_id=? AND owner_user_id=? AND status='open'""",
                (message.strip(), inquiry_id, owner_user_id),
            )
            if cur.rowcount != 1:
                raise HTTPException(status_code=409, detail="Inquiry was already answered")
            result = db.execute(
                "SELECT inquiry_id,business_id,status,reply,replied_at FROM hub_microbusiness_inquiries WHERE inquiry_id=?",
                (inquiry_id,),
            ).fetchone()
        self.create_notification(
            row["sender_user_id"], "business_inquiry_reply", "Business owner replied",
            "The owner replied to your business inquiry.",
            "business_inquiry", inquiry_id,
        )
        return dict(result)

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


@router.get("/data-export")
def export_my_earning_data(request: Request):
    """Export the authenticated account's own earning and marketplace records as JSON."""
    user = current_user(request)
    user_id = str(user["user_id"])
    earning = request.app.state.earning_store
    extended = request.app.state.earning_extended_store
    marketplace = request.app.state.hub_marketplace

    def rows(db, sql, params=(user_id,)):
        return [dict(row) for row in db.execute(sql, params).fetchall()]

    with earning.connect() as db:
        earning_data = {
            "opportunities": rows(db, "SELECT * FROM hub_opportunity_signals WHERE owner_user_id=? ORDER BY created_at"),
            "skill_evidence": rows(db, "SELECT * FROM hub_skill_evidence WHERE user_id=? ORDER BY created_at"),
            "microbusinesses": rows(db, "SELECT * FROM hub_microbusinesses WHERE owner_user_id=? ORDER BY created_at"),
            "business_inquiries": rows(db, """SELECT * FROM hub_microbusiness_inquiries
                WHERE owner_user_id=? OR sender_user_id=? ORDER BY created_at""", (user_id, user_id)),
            "opportunity_reports_submitted": rows(db, "SELECT * FROM hub_opportunity_reports WHERE reporter_user_id=? ORDER BY created_at"),
            "notifications": rows(db, "SELECT * FROM hub_user_notifications WHERE user_id=? ORDER BY created_at"),
        }

    with extended.connect() as db:
        learning_data = {
            "learning_enrollments": rows(db, "SELECT * FROM hub_learning_enrollments WHERE user_id=? ORDER BY enrolled_at"),
            "learning_completions": rows(db, "SELECT * FROM hub_learning_completions WHERE user_id=? ORDER BY completed_at"),
            "assessment_attempts": rows(db, "SELECT * FROM hub_learning_assessment_attempts WHERE user_id=? ORDER BY submitted_at"),
            "learning_projects": rows(db, "SELECT * FROM hub_learning_project_submissions WHERE user_id=? ORDER BY created_at"),
            "trust_review_requests": rows(db, "SELECT * FROM hub_trust_review_requests WHERE user_id=? ORDER BY created_at"),
            "plugin_submissions": rows(db, "SELECT * FROM hub_plugin_submissions WHERE seller_user_id=? ORDER BY created_at"),
            "review_actions": rows(db, "SELECT * FROM hub_earning_review_audit WHERE reviewer_user_id=? ORDER BY created_at"),
        }

    with marketplace._connect() as db:
        marketplace_data = {
            "service_listings": rows(db, "SELECT * FROM hub_listings WHERE provider_user_id=? ORDER BY created_at"),
            "service_demands": rows(db, "SELECT * FROM hub_demands WHERE buyer_user_id=? ORDER BY created_at"),
            "interests": rows(db, "SELECT * FROM hub_interests WHERE provider_user_id=? OR buyer_user_id=? ORDER BY created_at", (user_id, user_id)),
            "quotes": rows(db, "SELECT * FROM hub_quotes WHERE provider_user_id=? OR buyer_user_id=? ORDER BY created_at", (user_id, user_id)),
            "orders": rows(db, "SELECT * FROM hub_orders WHERE buyer_user_id=? OR provider_user_id=? ORDER BY created_at", (user_id, user_id)),
            "order_messages": rows(db, """SELECT m.* FROM hub_order_messages m
                JOIN hub_orders o ON o.order_id=m.order_id
                WHERE o.buyer_user_id=? OR o.provider_user_id=? ORDER BY m.created_at""", (user_id, user_id)),
            "disputes": rows(db, """SELECT d.* FROM hub_order_disputes d
                JOIN hub_orders o ON o.order_id=d.order_id
                WHERE o.buyer_user_id=? OR o.provider_user_id=? ORDER BY d.created_at""", (user_id, user_id)),
            "sandbox_ledger": rows(db, """SELECT * FROM hub_financial_ledger
                WHERE buyer_user_id=? OR provider_user_id=? ORDER BY created_at""", (user_id, user_id)),
            "sandbox_payment_events": rows(db, """SELECT e.provider,e.provider_event_id,e.event_type,
                e.order_id,e.amount_minor,e.currency,e.payload_sha256,e.created_at
                FROM hub_payment_events e JOIN hub_orders o ON o.order_id=e.order_id
                WHERE o.buyer_user_id=? OR o.provider_user_id=? ORDER BY e.created_at""", (user_id, user_id)),
        }

    categories = {**earning_data, **learning_data, **marketplace_data}
    return {
        "export_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "account_user_id": user_id,
        "scope": "records owned by or involving the authenticated account",
        "categories": categories,
        "record_counts": {name: len(items) for name, items in categories.items()},
        "deletion_supported": False,
        "note": "This export does not include records held by external providers or constitute a deletion request.",
    }

@router.get("/health")
def earning_health():
    return {"module": "WORLD EARNING ENGINE", "status": "available", "mode": "foundation"}

@router.post("/opportunities/{opportunity_id}/reports", status_code=201)
def report_opportunity(opportunity_id: str, payload: OpportunityReportCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.report_opportunity(
        str(user["user_id"]), opportunity_id, payload.reason, payload.description
    )

@router.get("/notifications/me")
def my_notifications(
    request: Request,
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
):
    user = current_user(request)
    items = request.app.state.earning_store.list_notifications(str(user["user_id"]), unread_only, limit)
    return {"items": items, "unread_count": request.app.state.earning_store.count_unread_notifications(str(user["user_id"]))}

@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.mark_notification_read(str(user["user_id"]), notification_id)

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

@router.post("/microbusinesses/public/{business_id}/inquiries", status_code=201)
def create_microbusiness_inquiry(business_id: str, payload: BusinessInquiryCreate, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.create_business_inquiry(
        str(user["user_id"]), business_id, payload.message
    )

@router.get("/microbusinesses/inquiries/me")
def my_microbusiness_inquiries(request: Request):
    user = current_user(request)
    return {"items": request.app.state.earning_store.business_inquiries(str(user["user_id"]))}

@router.get("/microbusinesses/inquiries/sent")
def my_sent_microbusiness_inquiries(request: Request):
    user = current_user(request)
    return {"items": request.app.state.earning_store.sent_business_inquiries(str(user["user_id"]))}

@router.post("/microbusinesses/inquiries/{inquiry_id}/reply")
def reply_microbusiness_inquiry(inquiry_id: str, payload: BusinessInquiryReply, request: Request):
    user = current_user(request)
    return request.app.state.earning_store.reply_business_inquiry(
        str(user["user_id"]), inquiry_id, payload.message
    )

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
