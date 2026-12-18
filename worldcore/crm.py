"""Tenant-scoped CRM entities, deduplication, consent and lead lifecycle."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_ENTITY_TYPES = frozenset({"customer", "contact", "lead"})
_LEAD_STATES = frozenset({"new", "qualified", "disqualified", "converted", "archived"})
_CONSENT_STATES = frozenset({"unknown", "granted", "denied", "withdrawn"})
_PURPOSES = frozenset({"marketing", "service_updates"})
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _text(value: str, field: str, maximum: int, optional: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value and optional:
        return ""
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


def _email(value: str | None) -> tuple[str | None, str | None]:
    if value is None or not value.strip():
        return None, None
    original = _text(value, "Email", 254)
    normalized = original.casefold()
    if not _EMAIL.fullmatch(normalized):
        raise ValueError("Email address is invalid")
    return original, normalized


class CustomerRelationshipStore:
    """SQLite CRM store; tenant scope is always supplied by trusted API context."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_crm_" + uuid4().hex + "?mode=memory&cache=shared"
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
                CREATE TABLE IF NOT EXISTS crm_entities (
                    entity_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL CHECK(entity_type IN ('customer','contact','lead')),
                    display_name TEXT NOT NULL,
                    email TEXT,
                    normalized_email TEXT,
                    company_name TEXT,
                    phone TEXT,
                    lifecycle_status TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_crm_email_tenant_unique
                    ON crm_entities(tenant_id,normalized_email) WHERE normalized_email IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_crm_entities_tenant_type
                    ON crm_entities(tenant_id,entity_type,lifecycle_status,created_at DESC);
                CREATE TABLE IF NOT EXISTS crm_consents (
                    consent_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    entity_id TEXT NOT NULL REFERENCES crm_entities(entity_id),
                    purpose TEXT NOT NULL CHECK(purpose IN ('marketing','service_updates')),
                    state TEXT NOT NULL CHECK(state IN ('unknown','granted','denied','withdrawn')),
                    evidence_reference TEXT,
                    captured_by TEXT NOT NULL,
                    captured_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,entity_id,purpose)
                );
                CREATE TABLE IF NOT EXISTS crm_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_crm_events_tenant_entity
                    ON crm_events(tenant_id,entity_id,event_id DESC);
                CREATE TRIGGER IF NOT EXISTS crm_events_no_update
                    BEFORE UPDATE ON crm_events BEGIN
                    SELECT RAISE(ABORT,'CRM events are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS crm_events_no_delete
                    BEFORE DELETE ON crm_events BEGIN
                    SELECT RAISE(ABORT,'CRM events are append-only');
                END;
            """)

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_entity(
        self, *, tenant_id: str, actor_id: str, entity_type: str,
        display_name: str, email: str | None = None, company_name: str = "",
        phone: str = "", source: str = "",
    ) -> dict[str, Any]:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        kind = _text(entity_type, "Entity type", 20).lower()
        if kind not in _ENTITY_TYPES:
            raise ValueError("Unsupported CRM entity type")
        name = _text(display_name, "Display name", 200)
        email_value, normalized = _email(email)
        company = _text(company_name, "Company name", 200, optional=True)
        phone_value = _text(phone, "Phone", 40, optional=True)
        source_value = _text(source, "Source", 120, optional=True)
        status = "new" if kind == "lead" else "active"
        entity_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    """INSERT INTO crm_entities
                       (entity_id,tenant_id,entity_type,display_name,email,normalized_email,
                        company_name,phone,lifecycle_status,source,created_by)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (entity_id,tenant,kind,name,email_value,normalized,company,phone_value,status,source_value,actor),
                )
            except sqlite3.IntegrityError as exc:
                existing = db.execute(
                    "SELECT entity_id,entity_type,display_name FROM crm_entities WHERE tenant_id=? AND normalized_email=?",
                    (tenant,normalized),
                ).fetchone() if normalized else None
                if existing:
                    raise ValueError({
                        "message": "A CRM entity with this email already exists in this organization",
                        "duplicate_entity_id": existing["entity_id"],
                        "duplicate_entity_type": existing["entity_type"],
                    }) from exc
                raise ValueError("CRM entity could not be created") from exc
            db.execute(
                "INSERT INTO crm_events(tenant_id,entity_id,actor_id,action,details_json) VALUES (?,?,?,'entity_created',?)",
                (tenant,entity_id,actor,json.dumps({"entity_type":kind,"source":source_value})),
            )
            row = db.execute("SELECT * FROM crm_entities WHERE tenant_id=? AND entity_id=?", (tenant,entity_id)).fetchone()
        return self._decode(row) or {}

    def list_entities(
        self, *, tenant_id: str, entity_type: str | None = None,
        lifecycle_status: str | None = None, query: str = "", limit: int = 50, offset: int = 0,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100 or not 0 <= offset <= 100_000:
            raise ValueError("Invalid CRM pagination bounds")
        if entity_type is not None and entity_type not in _ENTITY_TYPES:
            raise ValueError("Unsupported CRM entity type")
        if lifecycle_status is not None and lifecycle_status not in _LEAD_STATES | {"active","inactive","archived"}:
            raise ValueError("Unsupported CRM lifecycle status")
        sql = "SELECT * FROM crm_entities WHERE tenant_id=?"
        params: list[Any] = [tenant_id]
        if entity_type:
            sql += " AND entity_type=?"; params.append(entity_type)
        if lifecycle_status:
            sql += " AND lifecycle_status=?"; params.append(lifecycle_status)
        clean = query.strip()
        if clean:
            if len(clean) > 120:
                raise ValueError("CRM search query is too long")
            sql += " AND (display_name LIKE ? OR email LIKE ? OR company_name LIKE ?)"
            params.extend([f"%{clean}%",f"%{clean}%",f"%{clean}%"])
        sql += " ORDER BY created_at DESC,entity_id LIMIT ? OFFSET ?"
        params.extend([limit,offset])
        with self._lock, self._connect() as db:
            rows = db.execute(sql,params).fetchall()
        return [dict(row) for row in rows]

    def get_entity(self, *, tenant_id: str, entity_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM crm_entities WHERE tenant_id=? AND entity_id=?", (tenant_id,entity_id)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["consents"] = [dict(item) for item in db.execute(
                "SELECT purpose,state,evidence_reference,captured_by,captured_at FROM crm_consents WHERE tenant_id=? AND entity_id=? ORDER BY purpose",
                (tenant_id,entity_id),
            ).fetchall()]
        return result

    def qualify_lead(self, *, tenant_id: str, entity_id: str, actor_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM crm_entities WHERE tenant_id=? AND entity_id=? AND entity_type='lead'",
                (tenant_id,entity_id),
            ).fetchone()
            if row is None:
                return None
            if row["lifecycle_status"] != "new":
                raise ValueError("Only a new lead can be qualified")
            db.execute(
                "UPDATE crm_entities SET lifecycle_status='qualified',updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE tenant_id=? AND entity_id=? AND lifecycle_status='new'",
                (tenant_id,entity_id),
            )
            db.execute(
                "INSERT INTO crm_events(tenant_id,entity_id,actor_id,action) VALUES (?,?,?,'lead_qualified')",
                (tenant_id,entity_id,actor_id),
            )
            updated = db.execute("SELECT * FROM crm_entities WHERE tenant_id=? AND entity_id=?", (tenant_id,entity_id)).fetchone()
        return dict(updated)

    def set_consent(
        self, *, tenant_id: str, entity_id: str, purpose: str, state: str,
        actor_id: str, evidence_reference: str | None = None,
    ) -> dict[str, Any] | None:
        if purpose not in _PURPOSES or state not in _CONSENT_STATES:
            raise ValueError("Unsupported consent purpose or state")
        evidence = _text(evidence_reference, "Consent evidence reference", 1000) if evidence_reference else None
        if state in {"granted","denied","withdrawn"} and evidence is None:
            raise ValueError("A consent evidence reference is required for a recorded decision")
        consent_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM crm_entities WHERE tenant_id=? AND entity_id=?", (tenant_id,entity_id)).fetchone() is None:
                return None
            db.execute(
                """INSERT INTO crm_consents(consent_id,tenant_id,entity_id,purpose,state,evidence_reference,captured_by)
                   VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(tenant_id,entity_id,purpose) DO UPDATE SET
                   consent_id=excluded.consent_id,state=excluded.state,
                   evidence_reference=excluded.evidence_reference,captured_by=excluded.captured_by,
                   captured_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
                (consent_id,tenant_id,entity_id,purpose,state,evidence,actor_id),
            )
            db.execute(
                "INSERT INTO crm_events(tenant_id,entity_id,actor_id,action,details_json) VALUES (?,?,?,'consent_updated',?)",
                (tenant_id,entity_id,actor_id,json.dumps({"purpose":purpose,"state":state,"evidence_reference":evidence})),
            )
            row = db.execute(
                "SELECT purpose,state,evidence_reference,captured_by,captured_at FROM crm_consents WHERE tenant_id=? AND entity_id=? AND purpose=?",
                (tenant_id,entity_id,purpose),
            ).fetchone()
        return dict(row)

    def audit_history(self, *, tenant_id: str, entity_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Invalid CRM audit limit")
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT event_id,tenant_id,entity_id,actor_id,action,details_json,created_at FROM crm_events WHERE tenant_id=? AND entity_id=? ORDER BY event_id DESC LIMIT ?",
                (tenant_id,entity_id,limit),
            ).fetchall()
        result=[]
        for row in rows:
            item=dict(row); item["details"]=json.loads(item.pop("details_json")); result.append(item)
        return result
