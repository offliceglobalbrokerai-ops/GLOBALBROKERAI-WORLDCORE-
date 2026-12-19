"""Tenant-scoped document metadata, immutable versions and contract obligations.

Binary bytes are stored by an external storage adapter. This module records only
opaque storage references and caller-supplied metadata; it never accepts filesystem paths
or pretends to provide malware scanning, e-signatures or legal validation.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_STORAGE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
_MAX_BYTES = 250 * 1024 * 1024


def _text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    result = value.strip()
    if not result or len(result) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return result


def _iso_date(value: str, field: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must use YYYY-MM-DD format")
    return value


def _file_metadata(*, file_name: str, media_type: str, size_bytes: int,
                   sha256: str, storage_key: str) -> tuple[str, str, int, str, str]:
    name = _text(file_name, "File name", 240)
    if "/" in name or "\\" in name or name in {".", ".."}:
        raise ValueError("File name must not contain path components")
    mime = _text(media_type, "Media type", 120).lower()
    if "/" not in mime or any(ch.isspace() for ch in mime):
        raise ValueError("Media type must be a valid type/subtype value")
    if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or not 1 <= size_bytes <= _MAX_BYTES:
        raise ValueError("size_bytes must be between 1 byte and 250 MiB")
    digest = sha256.lower() if isinstance(sha256, str) else ""
    if not _SHA256.fullmatch(digest):
        raise ValueError("sha256 must be a 64-character hexadecimal digest")
    key = _text(storage_key, "Storage key", 200)
    if not _STORAGE_KEY.fullmatch(key):
        raise ValueError("storage_key must be an opaque adapter key, not a path or URL")
    return name, mime, size_bytes, digest, key


class BusinessDocumentStore:
    """Tenant-isolated document metadata, contract records and obligation tracking."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_documents_" + uuid4().hex + "?mode=memory&cache=shared"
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
                CREATE TABLE IF NOT EXISTS business_documents (
                    document_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('draft','review','approved','archived')),
                    approval_reference TEXT,
                    approved_by TEXT,
                    latest_version INTEGER NOT NULL CHECK(latest_version >= 1),
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,document_id)
                );
                CREATE INDEX IF NOT EXISTS idx_business_documents_tenant_status
                    ON business_documents(tenant_id,status,updated_at DESC);
                CREATE TABLE IF NOT EXISTS business_document_versions (
                    version_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    document_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL CHECK(version_number >= 1),
                    file_name TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL CHECK(size_bytes > 0),
                    sha256 TEXT NOT NULL CHECK(length(sha256)=64),
                    storage_key TEXT NOT NULL,
                    change_note TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,document_id,version_number),
                    UNIQUE(tenant_id,storage_key),
                    FOREIGN KEY(tenant_id,document_id)
                        REFERENCES business_documents(tenant_id,document_id)
                );
                CREATE INDEX IF NOT EXISTS idx_document_versions_tenant_doc
                    ON business_document_versions(tenant_id,document_id,version_number DESC);
                CREATE TABLE IF NOT EXISTS business_contracts (
                    contract_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    contract_number TEXT NOT NULL,
                    title TEXT NOT NULL,
                    counterparty_ref TEXT NOT NULL,
                    document_id TEXT,
                    currency_code TEXT,
                    value_minor INTEGER,
                    starts_on TEXT,
                    ends_on TEXT,
                    status TEXT NOT NULL CHECK(status IN
                        ('draft','review','approved','active','expired','terminated','archived')),
                    approval_reference TEXT,
                    signature_evidence_reference TEXT,
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,contract_number),
                    UNIQUE(tenant_id,contract_id),
                    FOREIGN KEY(tenant_id,document_id)
                        REFERENCES business_documents(tenant_id,document_id),
                    CHECK((currency_code IS NULL AND value_minor IS NULL) OR
                          (currency_code IS NOT NULL AND value_minor IS NOT NULL))
                );
                CREATE INDEX IF NOT EXISTS idx_business_contracts_tenant_status
                    ON business_contracts(tenant_id,status,updated_at DESC);
                CREATE TABLE IF NOT EXISTS business_contract_obligations (
                    obligation_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    contract_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    responsible_ref TEXT,
                    due_date TEXT,
                    status TEXT NOT NULL CHECK(status IN
                        ('open','in_progress','fulfilled','waived')),
                    evidence_reference TEXT,
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    FOREIGN KEY(tenant_id,contract_id)
                        REFERENCES business_contracts(tenant_id,contract_id)
                );
                CREATE INDEX IF NOT EXISTS idx_contract_obligations_tenant_contract
                    ON business_contract_obligations(tenant_id,contract_id,status,due_date);
                CREATE TABLE IF NOT EXISTS business_document_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_business_document_audit
                    ON business_document_audit(tenant_id,event_id DESC);
                CREATE TRIGGER IF NOT EXISTS document_versions_no_update
                    BEFORE UPDATE ON business_document_versions BEGIN
                    SELECT RAISE(ABORT,'document versions are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS document_versions_no_delete
                    BEFORE DELETE ON business_document_versions BEGIN
                    SELECT RAISE(ABORT,'document versions are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS document_audit_no_update
                    BEFORE UPDATE ON business_document_audit BEGIN
                    SELECT RAISE(ABORT,'document audit is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS document_audit_no_delete
                    BEFORE DELETE ON business_document_audit BEGIN
                    SELECT RAISE(ABORT,'document audit is immutable');
                END;
            """)

    @staticmethod
    def _audit(db: sqlite3.Connection, tenant: str, kind: str, entity_id: str,
               actor: str, action: str, details: dict[str, Any] | None = None) -> None:
        encoded = json.dumps(details or {}, sort_keys=True, separators=(",", ":"), allow_nan=False)
        db.execute("""INSERT INTO business_document_audit
            (tenant_id,entity_type,entity_id,actor_id,action,details_json)
            VALUES(?,?,?,?,?,?)""", (tenant, kind, entity_id, actor, action, encoded))

    @staticmethod
    def _version(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_document(self, *, tenant_id: str, actor_id: str, title: str,
                        category: str, file_name: str, media_type: str,
                        size_bytes: int, sha256: str, storage_key: str,
                        description: str = "", change_note: str = "") -> dict[str, Any]:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        clean_title = _text(title, "Document title", 240)
        clean_category = _text(category, "Document category", 80).lower()
        if len(description) > 4000:
            raise ValueError("Description exceeds 4000 characters")
        note = change_note.strip() if isinstance(change_note, str) else ""
        if len(note) > 1000:
            raise ValueError("Change note exceeds 1000 characters")
        meta = _file_metadata(file_name=file_name, media_type=media_type,
                              size_bytes=size_bytes, sha256=sha256, storage_key=storage_key)
        document_id, version_id = str(uuid4()), str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM business_document_versions WHERE tenant_id=? AND storage_key=?",
                          (tenant,meta[4])).fetchone():
                raise ValueError("Storage key is already registered in this organization")
            db.execute("""INSERT INTO business_documents
                (document_id,tenant_id,title,description,category,status,latest_version,created_by)
                VALUES(?,?,?,?,?,'draft',1,?)""",
                (document_id,tenant,clean_title,description,clean_category,actor))
            db.execute("""INSERT INTO business_document_versions
                (version_id,tenant_id,document_id,version_number,file_name,media_type,
                 size_bytes,sha256,storage_key,change_note,created_by)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (version_id,tenant,document_id,1,*meta,note,actor))
            self._audit(db,tenant,"document",document_id,actor,"created",
                        {"version":1,"sha256":meta[3],"size_bytes":meta[2]})
            doc = dict(db.execute("SELECT * FROM business_documents WHERE tenant_id=? AND document_id=?",
                                  (tenant,document_id)).fetchone())
            version = dict(db.execute("SELECT * FROM business_document_versions WHERE version_id=?",
                                      (version_id,)).fetchone())
        doc["latest"] = version
        return doc

    def add_document_version(self, *, tenant_id: str, actor_id: str, document_id: str,
                             expected_version: int, file_name: str, media_type: str,
                             size_bytes: int, sha256: str, storage_key: str,
                             change_note: str = "") -> dict[str, Any] | None:
        tenant = _text(tenant_id,"Tenant ID",200); actor = _text(actor_id,"Actor ID",200)
        doc_id = _text(document_id,"Document ID",100)
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version < 1:
            raise ValueError("expected_version must be a positive integer")
        note = change_note.strip() if isinstance(change_note,str) else ""
        if len(note)>1000: raise ValueError("Change note exceeds 1000 characters")
        meta = _file_metadata(file_name=file_name,media_type=media_type,size_bytes=size_bytes,
                              sha256=sha256,storage_key=storage_key)
        version_id = str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            doc=db.execute("SELECT * FROM business_documents WHERE tenant_id=? AND document_id=?",
                            (tenant,doc_id)).fetchone()
            if doc is None: return None
            if doc["status"] == "archived": raise ValueError("Archived documents cannot receive new versions")
            if doc["latest_version"] != expected_version:
                raise ValueError("Document version conflict; reload before adding a version")
            next_version=expected_version+1
            if db.execute("SELECT 1 FROM business_document_versions WHERE tenant_id=? AND storage_key=?",
                          (tenant,meta[4])).fetchone():
                raise ValueError("Storage key is already registered in this organization")
            db.execute("""INSERT INTO business_document_versions
                (version_id,tenant_id,document_id,version_number,file_name,media_type,
                 size_bytes,sha256,storage_key,change_note,created_by)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (version_id,tenant,doc_id,next_version,*meta,note,actor))
            db.execute("""UPDATE business_documents SET latest_version=?,version=version+1,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND document_id=? AND latest_version=?""",
                (next_version,tenant,doc_id,expected_version))
            self._audit(db,tenant,"document",doc_id,actor,"version_added",
                        {"version":next_version,"sha256":meta[3],"size_bytes":meta[2]})
            result=dict(db.execute("SELECT * FROM business_documents WHERE tenant_id=? AND document_id=?",
                                   (tenant,doc_id)).fetchone())
            result["latest"]=dict(db.execute("SELECT * FROM business_document_versions WHERE version_id=?",
                                             (version_id,)).fetchone())
        return result

    def list_documents(self, *, tenant_id: str, status: str | None = None,
                       category: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        tenant=_text(tenant_id,"Tenant ID",200)
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        if status is not None and status not in {"draft","review","approved","archived"}:
            raise ValueError("Invalid document status")
        sql="SELECT * FROM business_documents WHERE tenant_id=?"; args: list[Any]=[tenant]
        if status: sql+=" AND status=?"; args.append(status)
        if category: sql+=" AND category=?"; args.append(_text(category,"Category",80).lower())
        sql+=" ORDER BY updated_at DESC,document_id LIMIT ?"; args.append(limit)
        with self._lock,self._connect() as db:
            rows=db.execute(sql,args).fetchall()
            output=[]
            for row in rows:
                item=dict(row)
                item["latest"]=self._version(db.execute("""SELECT * FROM business_document_versions
                    WHERE tenant_id=? AND document_id=? AND version_number=?""",
                    (tenant,row["document_id"],row["latest_version"])).fetchone())
                output.append(item)
        return output

    def list_document_versions(self, *, tenant_id: str, document_id: str,
                               limit: int = 100) -> list[dict[str, Any]]:
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        with self._lock,self._connect() as db:
            if db.execute("SELECT 1 FROM business_documents WHERE tenant_id=? AND document_id=?",
                          (tenant_id,document_id)).fetchone() is None: return []
            rows=db.execute("""SELECT * FROM business_document_versions
                WHERE tenant_id=? AND document_id=? ORDER BY version_number DESC LIMIT ?""",
                (tenant_id,document_id,limit)).fetchall()
        return [dict(row) for row in rows]

    def transition_document(self, *, tenant_id: str, actor_id: str, document_id: str,
                            expected_version: int, status: str,
                            approval_reference: str | None = None) -> dict[str, Any] | None:
        allowed={"draft":{"review","archived"},"review":{"draft","approved","archived"},
                 "approved":{"archived"},"archived":set()}
        approval=_text(approval_reference,"Approval reference",1000) if approval_reference else None
        if status not in {"draft","review","approved","archived"}:
            raise ValueError("Invalid document status")
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM business_documents WHERE tenant_id=? AND document_id=?",
                           (tenant_id,document_id)).fetchone()
            if row is None:return None
            if row["version"] != expected_version:
                raise ValueError("Document state version conflict; reload before transition")
            # Workflow version is independent from the immutable file-version sequence.
            if status not in allowed[row["status"]]:
                raise ValueError("Invalid document status transition")
            if status=="approved" and not approval:
                raise ValueError("Approval evidence reference is required")
            db.execute("""UPDATE business_documents SET status=?,approval_reference=COALESCE(?,approval_reference),
                approved_by=CASE WHEN ?='approved' THEN ? ELSE approved_by END,
                version=version+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND document_id=? AND version=?""",
                (status,approval,status,actor_id,tenant_id,document_id,expected_version))
            self._audit(db,tenant_id,"document",document_id,actor_id,"status_changed",
                        {"from":row["status"],"to":status,"state_version":expected_version,
                         "approval_reference":approval})
            result=dict(db.execute("SELECT * FROM business_documents WHERE tenant_id=? AND document_id=?",
                                   (tenant_id,document_id)).fetchone())
        return result

    def create_contract(self, *, tenant_id: str, actor_id: str, contract_number: str,
                        title: str, counterparty_ref: str, document_id: str | None = None,
                        currency_code: str | None = None, value_minor: int | None = None,
                        starts_on: str | None = None, ends_on: str | None = None) -> dict[str, Any]:
        tenant=_text(tenant_id,"Tenant ID",200); actor=_text(actor_id,"Actor ID",200)
        number=_text(contract_number,"Contract number",80); name=_text(title,"Contract title",240)
        party=_text(counterparty_ref,"Counterparty reference",200)
        doc_id=_text(document_id,"Document ID",100) if document_id else None
        currency=currency_code.upper() if isinstance(currency_code,str) else None
        if currency is not None and not _CURRENCY.fullmatch(currency):
            raise ValueError("currency_code must be a three-letter ISO code")
        if value_minor is not None and (isinstance(value_minor,bool) or not isinstance(value_minor,int) or not 0<=value_minor<=9_000_000_000_000_000):
            raise ValueError("value_minor must be a non-negative integer")
        if (currency is None)!=(value_minor is None):
            raise ValueError("currency_code and value_minor must be provided together")
        start=_iso_date(starts_on,"starts_on") if starts_on else None
        end=_iso_date(ends_on,"ends_on") if ends_on else None
        if start and end and end<start: raise ValueError("ends_on cannot precede starts_on")
        contract_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if doc_id and db.execute("SELECT 1 FROM business_documents WHERE tenant_id=? AND document_id=?",
                                     (tenant,doc_id)).fetchone() is None:
                raise ValueError("Linked document does not exist in this organization")
            if db.execute("SELECT 1 FROM business_contracts WHERE tenant_id=? AND contract_number=?",
                          (tenant,number)).fetchone():
                raise ValueError("Contract number already exists in this organization")
            db.execute("""INSERT INTO business_contracts
                (contract_id,tenant_id,contract_number,title,counterparty_ref,document_id,
                 currency_code,value_minor,starts_on,ends_on,status,created_by)
                VALUES(?,?,?,?,?,?,?,?,?,?,'draft',?)""",
                (contract_id,tenant,number,name,party,doc_id,currency,value_minor,start,end,actor))
            self._audit(db,tenant,"contract",contract_id,actor,"created",{})
            row=dict(db.execute("SELECT * FROM business_contracts WHERE tenant_id=? AND contract_id=?",
                                (tenant,contract_id)).fetchone())
        return row

    def list_contracts(self, *, tenant_id: str, status: str | None = None,
                       limit: int = 100) -> list[dict[str, Any]]:
        if not 1<=limit<=200: raise ValueError("limit must be between 1 and 200")
        allowed={"draft","review","approved","active","expired","terminated","archived"}
        if status is not None and status not in allowed: raise ValueError("Invalid contract status")
        sql="SELECT * FROM business_contracts WHERE tenant_id=?"; args: list[Any]=[tenant_id]
        if status: sql+=" AND status=?"; args.append(status)
        sql+=" ORDER BY updated_at DESC,contract_id LIMIT ?";args.append(limit)
        with self._lock,self._connect() as db: rows=db.execute(sql,args).fetchall()
        return [dict(row) for row in rows]

    def transition_contract(self, *, tenant_id: str, actor_id: str, contract_id: str,
                            expected_version: int, status: str,
                            approval_reference: str | None = None,
                            signature_evidence_reference: str | None = None) -> dict[str, Any] | None:
        transitions={"draft":{"review","archived"},"review":{"draft","approved","archived"},
                     "approved":{"active","archived"},"active":{"expired","terminated"},
                     "expired":{"archived"},"terminated":{"archived"},"archived":set()}
        if status not in transitions:
            raise ValueError("Invalid contract status")
        approval=_text(approval_reference,"Approval reference",1000) if approval_reference else None
        signature=_text(signature_evidence_reference,"Signature evidence reference",1000) if signature_evidence_reference else None
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM business_contracts WHERE tenant_id=? AND contract_id=?",
                           (tenant_id,contract_id)).fetchone()
            if row is None:return None
            if row["version"]!=expected_version: raise ValueError("Contract version conflict; reload first")
            if status not in transitions[row["status"]]: raise ValueError("Invalid contract status transition")
            if status=="approved" and not approval: raise ValueError("Approval evidence reference is required")
            if status=="active" and not signature: raise ValueError("Signature evidence reference is required")
            db.execute("""UPDATE business_contracts SET status=?,approval_reference=COALESCE(?,approval_reference),
                signature_evidence_reference=COALESCE(?,signature_evidence_reference),
                version=version+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND contract_id=? AND version=?""",
                (status,approval,signature,tenant_id,contract_id,expected_version))
            self._audit(db,tenant_id,"contract",contract_id,actor_id,"status_changed",
                        {"from":row["status"],"to":status,"approval_reference":approval,
                         "signature_evidence_reference":signature})
            result=dict(db.execute("SELECT * FROM business_contracts WHERE tenant_id=? AND contract_id=?",
                                   (tenant_id,contract_id)).fetchone())
        return result

    def create_obligation(self, *, tenant_id: str, actor_id: str, contract_id: str,
                          title: str, description: str = "", responsible_ref: str | None = None,
                          due_date: str | None = None) -> dict[str, Any]:
        name=_text(title,"Obligation title",240)
        if len(description)>4000: raise ValueError("Description exceeds 4000 characters")
        due=_iso_date(due_date,"due_date") if due_date else None
        responsible=_text(responsible_ref,"Responsible reference",200) if responsible_ref else None
        obligation_id=str(uuid4())
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            contract=db.execute("SELECT status FROM business_contracts WHERE tenant_id=? AND contract_id=?",
                                 (tenant_id,contract_id)).fetchone()
            if contract is None:return None
            if contract["status"] in {"terminated","archived"}:
                raise ValueError("Cannot add obligations to terminated or archived contracts")
            db.execute("""INSERT INTO business_contract_obligations
                (obligation_id,tenant_id,contract_id,title,description,responsible_ref,due_date,status,created_by)
                VALUES(?,?,?,?,?,?,?,'open',?)""",
                (obligation_id,tenant_id,contract_id,name,description,responsible,due,actor_id))
            self._audit(db,tenant_id,"obligation",obligation_id,actor_id,"created",
                        {"contract_id":contract_id,"due_date":due})
            row=dict(db.execute("SELECT * FROM business_contract_obligations WHERE tenant_id=? AND obligation_id=?",
                                (tenant_id,obligation_id)).fetchone())
        return row

    def list_obligations(self, *, tenant_id: str, contract_id: str,
                         status: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        if not 1<=limit<=500: raise ValueError("limit must be between 1 and 500")
        if status is not None and status not in {"open","in_progress","fulfilled","waived"}:
            raise ValueError("Invalid obligation status")
        sql="SELECT * FROM business_contract_obligations WHERE tenant_id=? AND contract_id=?"
        args: list[Any]=[tenant_id,contract_id]
        if status:sql+=" AND status=?";args.append(status)
        sql+=" ORDER BY due_date IS NULL,due_date,created_at LIMIT ?";args.append(limit)
        with self._lock,self._connect() as db:rows=db.execute(sql,args).fetchall()
        return [dict(row) for row in rows]

    def update_obligation(self, *, tenant_id: str, actor_id: str, obligation_id: str,
                          expected_version: int, status: str,
                          evidence_reference: str | None = None) -> dict[str, Any] | None:
        transitions={"open":{"in_progress","fulfilled","waived"},
                     "in_progress":{"fulfilled","waived","open"},
                     "fulfilled":set(),"waived":set()}
        if status not in transitions:
            raise ValueError("Invalid obligation status")
        evidence=_text(evidence_reference,"Evidence reference",1000) if evidence_reference else None
        with self._lock,self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM business_contract_obligations WHERE tenant_id=? AND obligation_id=?",
                           (tenant_id,obligation_id)).fetchone()
            if row is None:return None
            if row["version"]!=expected_version:raise ValueError("Obligation version conflict; reload first")
            if status not in transitions[row["status"]]:raise ValueError("Invalid obligation status transition")
            if status=="fulfilled" and not evidence:raise ValueError("Fulfilment evidence reference is required")
            db.execute("""UPDATE business_contract_obligations SET status=?,evidence_reference=COALESCE(?,evidence_reference),
                version=version+1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND obligation_id=? AND version=?""",
                (status,evidence,tenant_id,obligation_id,expected_version))
            self._audit(db,tenant_id,"obligation",obligation_id,actor_id,"status_changed",
                        {"from":row["status"],"to":status,"evidence_reference":evidence})
            result=dict(db.execute("SELECT * FROM business_contract_obligations WHERE tenant_id=? AND obligation_id=?",
                                   (tenant_id,obligation_id)).fetchone())
        return result

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str,
                      limit: int = 100) -> list[dict[str, Any]]:
        if entity_type not in {"document","contract","obligation"}:raise ValueError("Invalid audit entity type")
        if not 1<=limit<=500:raise ValueError("limit must be between 1 and 500")
        with self._lock,self._connect() as db:
            rows=db.execute("""SELECT * FROM business_document_audit
                WHERE tenant_id=? AND entity_type=? AND entity_id=? ORDER BY event_id DESC LIMIT ?""",
                (tenant_id,entity_type,entity_id,limit)).fetchall()
        result=[]
        for row in rows:
            item=dict(row);item["details"]=json.loads(item.pop("details_json"));result.append(item)
        return result
