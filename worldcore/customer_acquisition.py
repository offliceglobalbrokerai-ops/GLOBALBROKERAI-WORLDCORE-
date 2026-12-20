"""Tenant-scoped customer acquisition primitives for WORLD CORE X.

CRM entities remain canonical for leads. This store owns acquisition metadata only.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_CAMPAIGN_STATES = {"draft", "scheduled", "active", "paused", "completed", "archived"}
_SOURCE_TYPES = {"website", "referral", "partner", "manual", "email", "advertising", "event", "import", "integration"}
_FOLLOWUP_STATES = {"open", "snoozed", "done", "cancelled"}
_ACTIVITY_TYPES = {"call", "email", "meeting", "note", "task", "status_change", "quote_created", "message_draft"}


def _required(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


class CustomerAcquisitionStore:
    """SQLite acquisition store sharing the application's existing database."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_acquisition_" + uuid4().hex + "?mode=memory&cache=shared"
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
                CREATE TABLE IF NOT EXISTS acq_campaigns (
                    campaign_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    objective TEXT NOT NULL DEFAULT '',
                    channel TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('draft','scheduled','active','paused','completed','archived')),
                    budget_minor INTEGER,
                    currency_code TEXT,
                    starts_at TEXT,
                    ends_at TEXT,
                    owner_user_id TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    CHECK(budget_minor IS NULL OR budget_minor >= 0),
                    CHECK(currency_code IS NULL OR length(currency_code)=3)
                );
                CREATE INDEX IF NOT EXISTS idx_acq_campaigns_tenant_status
                    ON acq_campaigns(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS acq_sources (
                    source_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    source_type TEXT NOT NULL CHECK(source_type IN
                        ('website','referral','partner','manual','email','advertising','event','import','integration')),
                    name TEXT NOT NULL,
                    provider_key TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,source_type,provider_key)
                );
                CREATE INDEX IF NOT EXISTS idx_acq_sources_tenant_active
                    ON acq_sources(tenant_id,is_active,source_type);
                CREATE TABLE IF NOT EXISTS acq_attributions (
                    attribution_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    lead_entity_id TEXT NOT NULL,
                    source_id TEXT NOT NULL REFERENCES acq_sources(source_id),
                    campaign_id TEXT REFERENCES acq_campaigns(campaign_id),
                    attribution_model TEXT NOT NULL CHECK(attribution_model IN ('first_touch','last_touch','manual')),
                    external_click_id_hash TEXT,
                    landing_path TEXT NOT NULL DEFAULT '',
                    captured_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_acq_attributions_tenant_lead
                    ON acq_attributions(tenant_id,lead_entity_id,captured_at DESC);
                CREATE INDEX IF NOT EXISTS idx_acq_attributions_tenant_campaign
                    ON acq_attributions(tenant_id,campaign_id,captured_at DESC);
                CREATE TABLE IF NOT EXISTS acq_activities (
                    activity_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    lead_entity_id TEXT NOT NULL,
                    activity_type TEXT NOT NULL CHECK(activity_type IN
                        ('call','email','meeting','note','task','status_change','quote_created','message_draft')),
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    occurred_at TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    external_reference TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_acq_activities_tenant_lead_time
                    ON acq_activities(tenant_id,lead_entity_id,occurred_at DESC);
                CREATE TABLE IF NOT EXISTS acq_followups (
                    followup_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    lead_entity_id TEXT NOT NULL,
                    assigned_to TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open','snoozed','done','cancelled')),
                    priority INTEGER NOT NULL DEFAULT 2 CHECK(priority BETWEEN 1 AND 3),
                    task_text TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_acq_followups_tenant_status_due
                    ON acq_followups(tenant_id,status,due_at);
                CREATE INDEX IF NOT EXISTS idx_acq_followups_tenant_assignee
                    ON acq_followups(tenant_id,assigned_to,status,due_at);
                CREATE TABLE IF NOT EXISTS acq_integration_events (
                    event_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_event_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    processing_status TEXT NOT NULL CHECK(processing_status IN ('received','processed','failed','ignored')),
                    received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    processed_at TEXT,
                    error_code TEXT,
                    UNIQUE(tenant_id,provider,provider_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_acq_integration_events_status
                    ON acq_integration_events(tenant_id,processing_status,received_at);
                CREATE TABLE IF NOT EXISTS acq_audit (
                    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_acq_audit_tenant_entity
                    ON acq_audit(tenant_id,entity_type,entity_id,audit_id DESC);
                CREATE TRIGGER IF NOT EXISTS acq_audit_no_update
                    BEFORE UPDATE ON acq_audit BEGIN
                    SELECT RAISE(ABORT,'acquisition audit is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS acq_audit_no_delete
                    BEFORE DELETE ON acq_audit BEGIN
                    SELECT RAISE(ABORT,'acquisition audit is append-only');
                END;
            """)

    @staticmethod
    def _audit(db: sqlite3.Connection, tenant: str, actor: str, kind: str,
               entity_id: str, action: str, details: dict[str, Any] | None = None) -> None:
        db.execute(
            "INSERT INTO acq_audit(tenant_id,actor_id,entity_type,entity_id,action,details_json) VALUES(?,?,?,?,?,?)",
            (tenant, actor, kind, entity_id, action, json.dumps(details or {}, sort_keys=True)),
        )

    @staticmethod
    def _require_lead(db: sqlite3.Connection, tenant: str, lead_id: str) -> None:
        row = db.execute(
            "SELECT 1 FROM crm_entities WHERE tenant_id=? AND entity_id=? AND entity_type='lead'",
            (tenant, lead_id),
        ).fetchone()
        if row is None:
            raise ValueError("Lead not found in this organization")

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_campaign(self, *, tenant_id: str, actor_id: str, name: str,
                        objective: str = "", channel: str = "website",
                        budget_minor: int | None = None, currency_code: str | None = None,
                        starts_at: str | None = None, ends_at: str | None = None) -> dict[str, Any]:
        tenant = _required(tenant_id, "Tenant ID", 200)
        actor = _required(actor_id, "Actor ID", 200)
        campaign_name = _required(name, "Campaign name", 160)
        channel_value = _required(channel, "Channel", 40).lower()
        objective_value = objective.strip()
        if len(objective_value) > 2000:
            raise ValueError("Objective is too long")
        if budget_minor is not None and (type(budget_minor) is not int or budget_minor < 0):
            raise ValueError("Budget must be a non-negative integer in minor units")
        currency = currency_code.upper() if currency_code else None
        if currency is not None and (len(currency) != 3 or not currency.isalpha()):
            raise ValueError("Currency code must be a three-letter code")
        if (starts_at and ends_at and ends_at <= starts_at):
            raise ValueError("Campaign end must be after start")
        campaign_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT INTO acq_campaigns
                   (campaign_id,tenant_id,name,objective,channel,status,budget_minor,currency_code,
                    starts_at,ends_at,owner_user_id)
                   VALUES(?,?,?,?,?,'draft',?,?,?,?,?)""",
                (campaign_id,tenant,campaign_name,objective_value,channel_value,budget_minor,currency,starts_at,ends_at,actor),
            )
            self._audit(db,tenant,actor,"campaign",campaign_id,"campaign_created")
            row = db.execute("SELECT * FROM acq_campaigns WHERE tenant_id=? AND campaign_id=?",
                             (tenant,campaign_id)).fetchone()
            return dict(row)

    def list_campaigns(self, *, tenant_id: str, status: str | None = None,
                       limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200 or offset < 0:
            raise ValueError("Invalid campaign pagination")
        if status is not None and status not in _CAMPAIGN_STATES:
            raise ValueError("Invalid campaign status")
        with self._connect() as db:
            if status:
                rows = db.execute(
                    "SELECT * FROM acq_campaigns WHERE tenant_id=? AND status=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (tenant_id,status,limit,offset)).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM acq_campaigns WHERE tenant_id=? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (tenant_id,limit,offset)).fetchall()
            return [dict(row) for row in rows]

    def transition_campaign(self, *, tenant_id: str, actor_id: str, campaign_id: str,
                            expected_version: int, status: str) -> dict[str, Any] | None:
        if status not in _CAMPAIGN_STATES:
            raise ValueError("Invalid campaign status")
        transitions = {"draft":{"scheduled","archived"}, "scheduled":{"active","paused","archived"},
                       "active":{"paused","completed"}, "paused":{"active","completed","archived"},
                       "completed":{"archived"}, "archived":set()}
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM acq_campaigns WHERE tenant_id=? AND campaign_id=?",
                             (tenant_id,campaign_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Campaign version conflict")
            if status not in transitions[row["status"]]:
                raise ValueError("Invalid campaign state transition")
            db.execute(
                """UPDATE acq_campaigns SET status=?,version=version+1,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE tenant_id=? AND campaign_id=? AND version=?""",
                (status,tenant_id,campaign_id,expected_version))
            self._audit(db,tenant_id,actor_id,"campaign",campaign_id,"campaign_status_changed",
                        {"from":row["status"],"to":status})
            return dict(db.execute("SELECT * FROM acq_campaigns WHERE tenant_id=? AND campaign_id=?",
                                   (tenant_id,campaign_id)).fetchone())

    def create_source(self, *, tenant_id: str, actor_id: str, source_type: str,
                      name: str, provider_key: str | None = None) -> dict[str, Any]:
        if source_type not in _SOURCE_TYPES:
            raise ValueError("Unsupported acquisition source type")
        tenant = _required(tenant_id,"Tenant ID",200)
        actor = _required(actor_id,"Actor ID",200)
        source_name = _required(name,"Source name",160)
        key = provider_key.strip() if provider_key else None
        if key and len(key) > 200:
            raise ValueError("Provider key is too long")
        source_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    "INSERT INTO acq_sources(source_id,tenant_id,source_type,name,provider_key) VALUES(?,?,?,?,?)",
                    (source_id,tenant,source_type,source_name,key))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Acquisition source already exists") from exc
            self._audit(db,tenant,actor,"source",source_id,"source_created")
            return dict(db.execute("SELECT * FROM acq_sources WHERE tenant_id=? AND source_id=?",
                                   (tenant,source_id)).fetchone())

    def list_sources(self, *, tenant_id: str, active_only: bool = True) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM acq_sources WHERE tenant_id=? AND (?=0 OR is_active=1) ORDER BY name",
                (tenant_id,0 if not active_only else 1)).fetchall()
            return [dict(row) for row in rows]

    def add_attribution(self, *, tenant_id: str, actor_id: str, lead_entity_id: str,
                        source_id: str, campaign_id: str | None = None,
                        attribution_model: str = "manual", external_click_id_hash: str | None = None,
                        landing_path: str = "") -> dict[str, Any]:
        if attribution_model not in {"first_touch","last_touch","manual"}:
            raise ValueError("Invalid attribution model")
        attribution_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_lead(db,tenant_id,lead_entity_id)
            source = db.execute("SELECT 1 FROM acq_sources WHERE tenant_id=? AND source_id=? AND is_active=1",
                                (tenant_id,source_id)).fetchone()
            if source is None:
                raise ValueError("Source not found or inactive in this organization")
            if campaign_id and db.execute(
                "SELECT 1 FROM acq_campaigns WHERE tenant_id=? AND campaign_id=?",
                (tenant_id,campaign_id)).fetchone() is None:
                raise ValueError("Campaign not found in this organization")
            db.execute(
                """INSERT INTO acq_attributions(attribution_id,tenant_id,lead_entity_id,source_id,
                   campaign_id,attribution_model,external_click_id_hash,landing_path)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (attribution_id,tenant_id,lead_entity_id,source_id,campaign_id,attribution_model,
                 external_click_id_hash,landing_path[:500]))
            self._audit(db,tenant_id,actor_id,"lead",lead_entity_id,"lead_attributed",
                        {"source_id":source_id,"campaign_id":campaign_id,"model":attribution_model})
            return dict(db.execute("SELECT * FROM acq_attributions WHERE tenant_id=? AND attribution_id=?",
                                   (tenant_id,attribution_id)).fetchone())

    def add_activity(self, *, tenant_id: str, actor_id: str, lead_entity_id: str,
                     activity_type: str, subject: str, body: str = "",
                     occurred_at: str | None = None, external_reference: str | None = None) -> dict[str, Any]:
        if activity_type not in _ACTIVITY_TYPES:
            raise ValueError("Unsupported acquisition activity type")
        subject_value = _required(subject,"Activity subject",200)
        if len(body) > 10000:
            raise ValueError("Activity body is too long")
        activity_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_lead(db,tenant_id,lead_entity_id)
            db.execute(
                """INSERT INTO acq_activities(activity_id,tenant_id,lead_entity_id,activity_type,
                   subject,body,occurred_at,created_by,external_reference)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (activity_id,tenant_id,lead_entity_id,activity_type,subject_value,body,
                 occurred_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),actor_id,external_reference))
            self._audit(db,tenant_id,actor_id,"lead",lead_entity_id,"activity_added",
                        {"activity_id":activity_id,"activity_type":activity_type})
            return dict(db.execute("SELECT * FROM acq_activities WHERE tenant_id=? AND activity_id=?",
                                   (tenant_id,activity_id)).fetchone())

    def list_activities(self, *, tenant_id: str, lead_entity_id: str,
                        limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Invalid activity limit")
        with self._connect() as db:
            self._require_lead(db,tenant_id,lead_entity_id)
            rows = db.execute(
                "SELECT * FROM acq_activities WHERE tenant_id=? AND lead_entity_id=? ORDER BY occurred_at DESC LIMIT ?",
                (tenant_id,lead_entity_id,limit)).fetchall()
            return [dict(row) for row in rows]

    def create_followup(self, *, tenant_id: str, actor_id: str, lead_entity_id: str,
                        assigned_to: str, due_at: str, task_text: str,
                        priority: int = 2) -> dict[str, Any]:
        if type(priority) is not int or priority not in {1,2,3}:
            raise ValueError("Priority must be 1, 2 or 3")
        text = _required(task_text,"Task text",1000)
        assignee = _required(assigned_to,"Assignee",200)
        followup_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_lead(db,tenant_id,lead_entity_id)
            db.execute(
                """INSERT INTO acq_followups(followup_id,tenant_id,lead_entity_id,assigned_to,
                   due_at,status,priority,task_text,created_by) VALUES(?,?,?,?,?,'open',?,?,?)""",
                (followup_id,tenant_id,lead_entity_id,assignee,due_at,priority,text,actor_id))
            self._audit(db,tenant_id,actor_id,"followup",followup_id,"followup_created",
                        {"lead_entity_id":lead_entity_id,"assigned_to":assignee})
            return dict(db.execute("SELECT * FROM acq_followups WHERE tenant_id=? AND followup_id=?",
                                   (tenant_id,followup_id)).fetchone())

    def list_followups(self, *, tenant_id: str, status: str | None = None,
                       assigned_to: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Invalid follow-up limit")
        if status is not None and status not in _FOLLOWUP_STATES:
            raise ValueError("Invalid follow-up status")
        sql = "SELECT * FROM acq_followups WHERE tenant_id=?"
        params: list[Any] = [tenant_id]
        if status is not None:
            sql += " AND status=?"
            params.append(status)
        if assigned_to is not None:
            sql += " AND assigned_to=?"
            params.append(assigned_to)
        sql += " ORDER BY due_at ASC LIMIT ?"
        params.append(limit)
        with self._connect() as db:
            rows = db.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def get_followup(self, *, tenant_id: str, followup_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM acq_followups WHERE tenant_id=? AND followup_id=?",
                (tenant_id,followup_id),
            ).fetchone()
            return dict(row) if row is not None else None

    def update_followup(self, *, tenant_id: str, actor_id: str, followup_id: str,
                        expected_version: int, status: str | None = None,
                        assigned_to: str | None = None, due_at: str | None = None) -> dict[str, Any] | None:
        if status is not None and status not in _FOLLOWUP_STATES:
            raise ValueError("Invalid follow-up status")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM acq_followups WHERE tenant_id=? AND followup_id=?",
                             (tenant_id,followup_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Follow-up version conflict")
            new_status = status or row["status"]
            allowed_transitions = {
                "open": {"snoozed", "done", "cancelled"},
                "snoozed": {"open", "done", "cancelled"},
                "done": set(),
                "cancelled": set(),
            }
            if status is not None and status not in allowed_transitions[row["status"]]:
                raise ValueError("Invalid follow-up state transition")
            new_assignee = _required(assigned_to,"Assignee",200) if assigned_to is not None else row["assigned_to"]
            new_due = due_at or row["due_at"]
            db.execute(
                """UPDATE acq_followups SET status=?,assigned_to=?,due_at=?,version=version+1,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE tenant_id=? AND followup_id=? AND version=?""",
                (new_status,new_assignee,new_due,tenant_id,followup_id,expected_version))
            self._audit(db,tenant_id,actor_id,"followup",followup_id,"followup_updated",
                        {"status":new_status,"assigned_to":new_assignee})
            return dict(db.execute("SELECT * FROM acq_followups WHERE tenant_id=? AND followup_id=?",
                                   (tenant_id,followup_id)).fetchone())

    def record_integration_event(self, *, tenant_id: str, provider: str,
                                 provider_event_id: str, event_type: str,
                                 payload_hash: str) -> dict[str, Any]:
        values = [_required(v,n,200) for v,n in (
            (tenant_id,"Tenant ID"),(provider,"Provider"),
            (provider_event_id,"Provider event ID"),(event_type,"Event type"),
            (payload_hash,"Payload hash"))]
        event_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """INSERT INTO acq_integration_events(event_id,tenant_id,provider,provider_event_id,
                   event_type,payload_hash,processing_status) VALUES(?,?,?,?,?,?,'received')
                   ON CONFLICT(tenant_id,provider,provider_event_id) DO NOTHING""",
                (event_id,*values))
            row = db.execute(
                "SELECT * FROM acq_integration_events WHERE tenant_id=? AND provider=? AND provider_event_id=?",
                (tenant_id,provider,provider_event_id)).fetchone()
            return {**dict(row),"duplicate":row["event_id"] != event_id}

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str,
                      limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Invalid acquisition audit limit")
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM acq_audit WHERE tenant_id=? AND entity_type=? AND entity_id=?
                   ORDER BY audit_id DESC LIMIT ?""",
                (tenant_id,entity_type,entity_id,limit)).fetchall()
            return [dict(row) for row in rows]
