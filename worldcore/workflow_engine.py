"""Tenant-scoped workflow definitions, guarded runs, approvals and audit history.

This engine records and coordinates workflow state. It deliberately does not execute
arbitrary code or external side effects; workers must integrate through explicit,
capability-checked adapters and report outcomes with idempotency keys.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")
_CAPABILITY = re.compile(r"^[a-z][a-z0-9_.:-]{1,119}$")
_MAX_JSON = 64 * 1024


def _text(value: str, field: str, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


def _json_object(value: dict[str, Any], field: str = "payload") -> str:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object")
    forbidden = {"password", "passwd", "secret", "token", "access_token", "refresh_token",
                 "api_key", "private_key", "authorization", "cookie", "credential"}
    def inspect(node: Any) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                if str(key).strip().lower() in forbidden:
                    raise ValueError(f"{field} must not contain credentials or secrets")
                inspect(child)
        elif isinstance(node, list):
            for child in node:
                inspect(child)
    inspect(value)
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must contain finite JSON values only") from exc
    if len(encoded.encode("utf-8")) > _MAX_JSON:
        raise ValueError(f"{field} exceeds 64 KiB")
    return encoded


def _decode(value: str) -> Any:
    return json.loads(value)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _workflow_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not 1 <= len(steps) <= 50:
        raise ValueError("A workflow must contain between 1 and 50 steps")
    result = []
    seen = set()
    for item in steps:
        if not isinstance(item, dict):
            raise ValueError("Each workflow step must be an object")
        key = _text(item.get("key"), "Step key", 100)
        if not _KEY.fullmatch(key) or key in seen:
            raise ValueError("Step keys must be unique safe identifiers")
        seen.add(key)
        title = _text(item.get("title"), "Step title", 200)
        capability = _text(item.get("required_capability"), "Required capability", 120)
        if not _CAPABILITY.fullmatch(capability):
            raise ValueError("Invalid required capability identifier")
        approval = item.get("approval_required", False)
        if not isinstance(approval, bool):
            raise ValueError("approval_required must be boolean")
        attempts = item.get("max_attempts", 1)
        if isinstance(attempts, bool) or not isinstance(attempts, int) or not 1 <= attempts <= 10:
            raise ValueError("max_attempts must be an integer from 1 to 10")
        result.append({"key": key, "title": title, "required_capability": capability,
                       "approval_required": approval, "max_attempts": attempts})
    return result


class WorkflowStore:
    """Persistent workflow governance and execution-state store, isolated by tenant."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = ("file:worldcore_workflows_" + uuid4().hex + "?mode=memory&cache=shared"
                              if self._memory else raw)
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._memory else None
        if not self._memory:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._memory)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS workflow_definitions (
                    workflow_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    steps_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','disabled')),
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,workflow_id),
                    UNIQUE(tenant_id,name)
                );
                CREATE INDEX IF NOT EXISTS idx_workflow_definitions_tenant
                    ON workflow_definitions(tenant_id,status,updated_at DESC);
                CREATE TABLE IF NOT EXISTS workflow_capability_grants (
                    grant_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    principal_ref TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    granted_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    revoked_at TEXT,
                    UNIQUE(tenant_id,principal_ref,capability)
                );
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    run_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    workflow_id TEXT NOT NULL,
                    workflow_version INTEGER NOT NULL,
                    requested_by TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN
                        ('queued','awaiting_approval','running','succeeded','failed','cancelled')),
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,idempotency_key),
                    UNIQUE(tenant_id,run_id),
                    FOREIGN KEY(tenant_id,workflow_id)
                        REFERENCES workflow_definitions(tenant_id,workflow_id)
                );
                CREATE INDEX IF NOT EXISTS idx_workflow_runs_tenant_status
                    ON workflow_runs(tenant_id,status,created_at DESC);
                CREATE TABLE IF NOT EXISTS workflow_run_steps (
                    step_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    step_key TEXT NOT NULL,
                    ordinal INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    required_capability TEXT NOT NULL,
                    approval_required INTEGER NOT NULL CHECK(approval_required IN (0,1)),
                    max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL CHECK(status IN
                        ('queued','awaiting_approval','running','succeeded','failed','skipped')),
                    approval_by TEXT,
                    approval_reference TEXT,
                    worker_ref TEXT,
                    lease_until TEXT,
                    retry_after TEXT,
                    result_json TEXT,
                    last_error TEXT,
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    UNIQUE(tenant_id,run_id,step_key),
                    UNIQUE(tenant_id,run_id,ordinal),
                    FOREIGN KEY(tenant_id,run_id) REFERENCES workflow_runs(tenant_id,run_id)
                );
                CREATE TABLE IF NOT EXISTS workflow_audit (
                    event_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor_ref TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_workflow_audit_entity
                    ON workflow_audit(tenant_id,entity_type,entity_id,created_at);
                CREATE TRIGGER IF NOT EXISTS workflow_audit_no_update
                    BEFORE UPDATE ON workflow_audit BEGIN
                    SELECT RAISE(ABORT,'workflow audit is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS workflow_audit_no_delete
                    BEFORE DELETE ON workflow_audit BEGIN
                    SELECT RAISE(ABORT,'workflow audit is immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS workflow_steps_no_delete
                    BEFORE DELETE ON workflow_run_steps BEGIN
                    SELECT RAISE(ABORT,'workflow run steps are immutable records');
                END;
            """)

    def _audit(self, db: sqlite3.Connection, tenant: str, entity_type: str, entity_id: str,
               actor: str, action: str, details: dict[str, Any]) -> None:
        db.execute("""INSERT INTO workflow_audit
            (event_id,tenant_id,entity_type,entity_id,actor_ref,action,details_json)
            VALUES(?,?,?,?,?,?,?)""",
            (uuid4().hex, tenant, entity_type, entity_id, actor, action, _json_object(details)))

    def create_definition(self, *, tenant_id: str, actor_id: str, name: str,
                          description: str = "", steps: list[dict[str, Any]]) -> dict[str, Any]:
        tenant = _text(tenant_id, "Tenant", 200)
        actor = _text(actor_id, "Actor", 200)
        workflow_name = _text(name, "Workflow name", 160)
        desc = description.strip() if isinstance(description, str) else None
        if desc is None or len(desc) > 4000:
            raise ValueError("Description must be text up to 4000 characters")
        normalized = _workflow_steps(steps)
        workflow_id = uuid4().hex
        with self._lock, self._connect() as db:
            db.execute("""INSERT INTO workflow_definitions
                (workflow_id,tenant_id,name,description,steps_json,status,created_by)
                VALUES(?,?,?,?,?,'active',?)""",
                (workflow_id,tenant,workflow_name,desc,_json_object({"steps":normalized}),actor))
            self._audit(db,tenant,"workflow",workflow_id,actor,"created",
                        {"name":workflow_name,"step_count":len(normalized)})
        return self.get_definition(tenant_id=tenant, workflow_id=workflow_id)

    def get_definition(self, *, tenant_id: str, workflow_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM workflow_definitions WHERE tenant_id=? AND workflow_id=?",
                             (tenant_id,workflow_id)).fetchone()
        if row is None:
            return None
        value = dict(row)
        value["steps"] = _decode(value.pop("steps_json"))["steps"]
        return value

    def list_definitions(self, *, tenant_id: str, status: str | None = None,
                         limit: int = 100) -> list[dict[str, Any]]:
        if status is not None and status not in {"active","disabled"}:
            raise ValueError("Invalid workflow status")
        with self._connect() as db:
            rows = db.execute("SELECT workflow_id FROM workflow_definitions WHERE tenant_id=? "
                              + ("AND status=? " if status else "")
                              + "ORDER BY updated_at DESC LIMIT ?",
                              (tenant_id,status,limit) if status else (tenant_id,limit)).fetchall()
        return [self.get_definition(tenant_id=tenant_id,workflow_id=r["workflow_id"]) for r in rows]

    def set_definition_status(self, *, tenant_id: str, actor_id: str, workflow_id: str,
                              expected_version: int, status: str) -> dict[str, Any] | None:
        if status not in {"active","disabled"}:
            raise ValueError("Invalid workflow status")
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM workflow_definitions WHERE tenant_id=? AND workflow_id=?",
                             (tenant_id,workflow_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Workflow definition version conflict")
            db.execute("""UPDATE workflow_definitions SET status=?,version=version+1,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE tenant_id=? AND workflow_id=? AND version=?""",
                (status,tenant_id,workflow_id,expected_version))
            self._audit(db,tenant_id,"workflow",workflow_id,actor_id,"status_changed",
                        {"from":row["status"],"to":status,"version":expected_version})
        return self.get_definition(tenant_id=tenant_id,workflow_id=workflow_id)

    def grant_capability(self, *, tenant_id: str, actor_id: str, principal_ref: str,
                         capability: str) -> dict[str, Any]:
        principal = _text(principal_ref,"Principal",200)
        cap = _text(capability,"Capability",120)
        if not _CAPABILITY.fullmatch(cap):
            raise ValueError("Invalid capability identifier")
        with self._lock, self._connect() as db:
            row = db.execute("""SELECT * FROM workflow_capability_grants
                WHERE tenant_id=? AND principal_ref=? AND capability=?""",
                (tenant_id,principal,cap)).fetchone()
            if row and row["revoked_at"] is None:
                return dict(row)
            if row:
                db.execute("""UPDATE workflow_capability_grants SET granted_by=?,created_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                    revoked_at=NULL WHERE grant_id=?""",(actor_id,row["grant_id"]))
                grant_id=row["grant_id"]
            else:
                grant_id=uuid4().hex
                db.execute("""INSERT INTO workflow_capability_grants
                    (grant_id,tenant_id,principal_ref,capability,granted_by)
                    VALUES(?,?,?,?,?)""",(grant_id,tenant_id,principal,cap,actor_id))
            self._audit(db,tenant_id,"capability_grant",grant_id,actor_id,"granted",
                        {"principal_ref":principal,"capability":cap})
            result=db.execute("SELECT * FROM workflow_capability_grants WHERE grant_id=?",(grant_id,)).fetchone()
        return dict(result)

    def revoke_capability(self, *, tenant_id: str, actor_id: str, grant_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row=db.execute("SELECT * FROM workflow_capability_grants WHERE tenant_id=? AND grant_id=?",
                           (tenant_id,grant_id)).fetchone()
            if row is None:
                return None
            if row["revoked_at"] is None:
                db.execute("UPDATE workflow_capability_grants SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE grant_id=?",
                           (grant_id,))
                self._audit(db,tenant_id,"capability_grant",grant_id,actor_id,"revoked",
                            {"principal_ref":row["principal_ref"],"capability":row["capability"]})
            return dict(db.execute("SELECT * FROM workflow_capability_grants WHERE grant_id=?",
                                   (grant_id,)).fetchone())

    def _has_capability(self, db: sqlite3.Connection, tenant: str, principal: str, capability: str) -> bool:
        return db.execute("""SELECT 1 FROM workflow_capability_grants
            WHERE tenant_id=? AND principal_ref=? AND capability=? AND revoked_at IS NULL""",
            (tenant,principal,capability)).fetchone() is not None

    def start_run(self, *, tenant_id: str, actor_id: str, workflow_id: str,
                  idempotency_key: str, input_data: dict[str, Any] | None = None) -> dict[str, Any]:
        key = _text(idempotency_key,"Idempotency key",100)
        if not _KEY.fullmatch(key):
            raise ValueError("Invalid idempotency key")
        encoded_input = _json_object(input_data or {}, "input")
        with self._lock, self._connect() as db:
            existing=db.execute("SELECT * FROM workflow_runs WHERE tenant_id=? AND idempotency_key=?",
                                (tenant_id,key)).fetchone()
            if existing:
                if existing["workflow_id"] != workflow_id or existing["input_json"] != encoded_input:
                    raise ValueError("Idempotency key was already used with different run input")
                return self.get_run(tenant_id=tenant_id,run_id=existing["run_id"])
            definition=db.execute("SELECT * FROM workflow_definitions WHERE tenant_id=? AND workflow_id=?",
                                  (tenant_id,workflow_id)).fetchone()
            if definition is None or definition["status"]!="active":
                raise ValueError("Active workflow definition not found")
            spec=_decode(definition["steps_json"])["steps"]
            run_id=uuid4().hex
            db.execute("""INSERT INTO workflow_runs
                (run_id,tenant_id,workflow_id,workflow_version,requested_by,idempotency_key,input_json,status)
                VALUES(?,?,?,?,?,?,?,'queued')""",
                (run_id,tenant_id,workflow_id,definition["version"],actor_id,key,encoded_input))
            for ordinal,step in enumerate(spec):
                step_id=uuid4().hex
                status="awaiting_approval" if step["approval_required"] else "queued"
                db.execute("""INSERT INTO workflow_run_steps
                    (step_id,tenant_id,run_id,step_key,ordinal,title,required_capability,
                     approval_required,max_attempts,status)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (step_id,tenant_id,run_id,step["key"],ordinal,step["title"],
                     step["required_capability"],int(step["approval_required"]),
                     step["max_attempts"],status))
            initial="awaiting_approval" if any(s["approval_required"] for s in spec) else "queued"
            db.execute("UPDATE workflow_runs SET status=? WHERE run_id=?",(initial,run_id))
            self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"started",
                        {"workflow_id":workflow_id,"workflow_version":definition["version"],
                         "idempotency_key":key,"step_count":len(spec)})
        return self.get_run(tenant_id=tenant_id,run_id=run_id)

    def get_run(self, *, tenant_id: str, run_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row=db.execute("SELECT * FROM workflow_runs WHERE tenant_id=? AND run_id=?",
                           (tenant_id,run_id)).fetchone()
            if row is None:
                return None
            steps=db.execute("""SELECT * FROM workflow_run_steps
                WHERE tenant_id=? AND run_id=? ORDER BY ordinal""",(tenant_id,run_id)).fetchall()
        result=dict(row)
        result["input"]=_decode(result.pop("input_json"))
        result["steps"]=[dict(s) for s in steps]
        for step in result["steps"]:
            step["action_idempotency_key"] = f"worldcore:{tenant_id}:{run_id}:{step['step_key']}"
            if step["result_json"] is not None:
                step["result"]=_decode(step.pop("result_json"))
            else:
                step.pop("result_json")
        return result

    def list_runs(self, *, tenant_id: str, status: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        allowed={"queued","awaiting_approval","running","succeeded","failed","cancelled"}
        if status is not None and status not in allowed:
            raise ValueError("Invalid workflow run status")
        with self._connect() as db:
            rows=db.execute("SELECT run_id FROM workflow_runs WHERE tenant_id=? "+
                ("AND status=? " if status else "")+"ORDER BY created_at DESC LIMIT ?",
                (tenant_id,status,limit) if status else (tenant_id,limit)).fetchall()
        return [self.get_run(tenant_id=tenant_id,run_id=r["run_id"]) for r in rows]

    def approve_step(self, *, tenant_id: str, actor_id: str, run_id: str, step_key: str,
                     approval_reference: str, expected_version: int) -> dict[str, Any] | None:
        reference=_text(approval_reference,"Approval reference",1000)
        with self._lock, self._connect() as db:
            step=db.execute("""SELECT s.*,r.requested_by,r.status AS run_status
                FROM workflow_run_steps s JOIN workflow_runs r
                ON r.tenant_id=s.tenant_id AND r.run_id=s.run_id
                WHERE s.tenant_id=? AND s.run_id=? AND s.step_key=?""",
                (tenant_id,run_id,step_key)).fetchone()
            if step is None:
                return None
            if step["run_status"] in {"succeeded","failed","cancelled"}:
                raise ValueError("Workflow run is terminal")
            if not step["approval_required"] or step["status"]!="awaiting_approval":
                raise ValueError("Step is not awaiting approval")
            if step["requested_by"]==actor_id:
                raise ValueError("Workflow requester cannot approve their own run")
            if step["version"]!=expected_version:
                raise ValueError("Workflow step version conflict")
            db.execute("""UPDATE workflow_run_steps SET status='queued',approval_by=?,
                approval_reference=?,version=version+1 WHERE tenant_id=? AND step_id=? AND version=?""",
                (actor_id,reference,tenant_id,step["step_id"],expected_version))
            self._refresh_run(db,tenant_id,run_id,actor_id)
            self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"step_approved",
                        {"step_key":step_key,"approval_reference":reference})
        return self.get_run(tenant_id=tenant_id,run_id=run_id)

    def claim_step(self, *, tenant_id: str, actor_id: str, run_id: str, step_key: str,
                   lease_seconds: int = 120) -> dict[str, Any] | None:
        if isinstance(lease_seconds,bool) or not isinstance(lease_seconds,int) or not 15<=lease_seconds<=900:
            raise ValueError("lease_seconds must be between 15 and 900")
        exhausted = False
        with self._lock, self._connect() as db:
            step=db.execute("""SELECT s.*,r.status AS run_status FROM workflow_run_steps s
                JOIN workflow_runs r ON r.tenant_id=s.tenant_id AND r.run_id=s.run_id
                WHERE s.tenant_id=? AND s.run_id=? AND s.step_key=?""",
                (tenant_id,run_id,step_key)).fetchone()
            if step is None:
                return None
            if step["run_status"] in {"succeeded","failed","cancelled"}:
                raise ValueError("Workflow run is terminal")
            if not self._has_capability(db,tenant_id,actor_id,step["required_capability"]):
                raise PermissionError("Worker lacks the required tenant capability")
            if step["status"]=="running":
                lease_expired = bool(step["lease_until"]) and datetime.fromisoformat(
                    step["lease_until"].replace("Z","+00:00")) < _now()
                if not lease_expired:
                    raise ValueError("Step is already leased by a worker")
                if step["attempts"] >= step["max_attempts"]:
                    db.execute("""UPDATE workflow_run_steps SET status='failed',worker_ref=NULL,
                        lease_until=NULL,last_error='Worker lease expired after maximum attempts',
                        version=version+1 WHERE tenant_id=? AND step_id=?""",
                        (tenant_id,step["step_id"]))
                    self._refresh_run(db,tenant_id,run_id,actor_id)
                    self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"step_lease_exhausted",
                                {"step_key":step_key,"attempts":step["attempts"]})
                    exhausted = True
                else:
                    db.execute("""UPDATE workflow_run_steps SET status='queued',worker_ref=NULL,
                        lease_until=NULL,retry_after=NULL,last_error='Worker lease expired',
                        version=version+1 WHERE tenant_id=? AND step_id=?""",
                        (tenant_id,step["step_id"]))
                    self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"step_lease_expired",
                                {"step_key":step_key,"attempts":step["attempts"]})
                    step=db.execute("SELECT * FROM workflow_run_steps WHERE tenant_id=? AND step_id=?",
                                    (tenant_id,step["step_id"])).fetchone()
            if not exhausted:
                if step["status"]!="queued":
                    raise ValueError("Step is not ready to be claimed")
                if step["ordinal"]>0:
                    previous=db.execute("""SELECT status FROM workflow_run_steps
                        WHERE tenant_id=? AND run_id=? AND ordinal=?""",
                        (tenant_id,run_id,step["ordinal"]-1)).fetchone()
                    if previous is None or previous["status"]!="succeeded":
                        raise ValueError("Previous workflow step has not succeeded")
                now=_now()
                if step["retry_after"] and datetime.fromisoformat(step["retry_after"].replace("Z","+00:00"))>now:
                    raise ValueError("Workflow step retry backoff has not elapsed")
                lease_until=_iso(now+timedelta(seconds=lease_seconds))
                db.execute("""UPDATE workflow_run_steps SET status='running',attempts=attempts+1,
                    worker_ref=?,lease_until=?,version=version+1
                    WHERE tenant_id=? AND step_id=? AND version=?""",
                    (actor_id,lease_until,tenant_id,step["step_id"],step["version"]))
                db.execute("""UPDATE workflow_runs SET status='running',version=version+1,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE tenant_id=? AND run_id=?""",
                    (tenant_id,run_id))
                self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"step_claimed",
                            {"step_key":step_key,"attempt":step["attempts"]+1,"lease_until":lease_until})
        return self.get_run(tenant_id=tenant_id,run_id=run_id)

    def complete_step(self, *, tenant_id: str, actor_id: str, run_id: str, step_key: str,
                      expected_version: int, success: bool, result: dict[str, Any] | None = None,
                      error: str | None = None, retry_delay_seconds: int = 30) -> dict[str, Any] | None:
        if not isinstance(success,bool):
            raise ValueError("success must be boolean")
        if isinstance(retry_delay_seconds,bool) or not isinstance(retry_delay_seconds,int) or not 1<=retry_delay_seconds<=3600:
            raise ValueError("retry_delay_seconds must be between 1 and 3600")
        encoded=_json_object(result or {},"result") if success else None
        safe_error=(error or "Worker reported failure").strip()[:1000] if not success else None
        with self._lock, self._connect() as db:
            step=db.execute("""SELECT * FROM workflow_run_steps
                WHERE tenant_id=? AND run_id=? AND step_key=?""",(tenant_id,run_id,step_key)).fetchone()
            if step is None:
                return None
            if step["status"]!="running" or step["worker_ref"]!=actor_id:
                raise PermissionError("Only the current step lease owner may report its outcome")
            if step["version"]!=expected_version:
                raise ValueError("Workflow step version conflict")
            if step["lease_until"] and datetime.fromisoformat(step["lease_until"].replace("Z","+00:00"))<_now():
                raise ValueError("Workflow step lease expired")
            if success:
                new_status="succeeded"
                retry_after=None
            elif step["attempts"]<step["max_attempts"]:
                new_status="queued"
                retry_after=_iso(_now()+timedelta(seconds=retry_delay_seconds))
            else:
                new_status="failed"
                retry_after=None
            db.execute("""UPDATE workflow_run_steps SET status=?,result_json=?,last_error=?,
                retry_after=?,lease_until=NULL,worker_ref=NULL,version=version+1
                WHERE tenant_id=? AND step_id=? AND version=?""",
                (new_status,encoded,safe_error,retry_after,tenant_id,step["step_id"],expected_version))
            self._refresh_run(db,tenant_id,run_id,actor_id)
            self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"step_succeeded" if success else "step_failed",
                        {"step_key":step_key,"attempt":step["attempts"],"status":new_status,
                         "error":safe_error,"retry_after":retry_after})
        return self.get_run(tenant_id=tenant_id,run_id=run_id)

    def _refresh_run(self, db: sqlite3.Connection, tenant: str, run_id: str, actor: str) -> None:
        rows=db.execute("SELECT status FROM workflow_run_steps WHERE tenant_id=? AND run_id=?",
                        (tenant,run_id)).fetchall()
        statuses=[r["status"] for r in rows]
        if statuses and all(s=="succeeded" for s in statuses):
            status="succeeded"
        elif any(s=="failed" for s in statuses):
            status="failed"
        elif any(s=="running" for s in statuses):
            status="running"
        elif any(s=="awaiting_approval" for s in statuses):
            status="awaiting_approval"
        else:
            status="queued"
        db.execute("""UPDATE workflow_runs SET status=?,version=version+1,
            updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE tenant_id=? AND run_id=?""",
            (status,tenant,run_id))

    def cancel_run(self, *, tenant_id: str, actor_id: str, run_id: str,
                   expected_version: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            run=db.execute("SELECT * FROM workflow_runs WHERE tenant_id=? AND run_id=?",
                           (tenant_id,run_id)).fetchone()
            if run is None:
                return None
            if run["requested_by"] != actor_id:
                raise PermissionError("Only the workflow requester may cancel this run")
            if run["version"]!=expected_version:
                raise ValueError("Workflow run version conflict")
            if run["status"] in {"succeeded","failed","cancelled"}:
                raise ValueError("Workflow run is already terminal")
            db.execute("""UPDATE workflow_run_steps SET status='skipped',version=version+1,
                lease_until=NULL,worker_ref=NULL WHERE tenant_id=? AND run_id=?
                AND status IN ('queued','awaiting_approval','running')""",(tenant_id,run_id))
            db.execute("""UPDATE workflow_runs SET status='cancelled',version=version+1,
                updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE tenant_id=? AND run_id=?""",
                (tenant_id,run_id))
            self._audit(db,tenant_id,"workflow_run",run_id,actor_id,"cancelled",{"version":expected_version})
        return self.get_run(tenant_id=tenant_id,run_id=run_id)

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str,
                      limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows=db.execute("""SELECT * FROM workflow_audit WHERE tenant_id=? AND entity_type=?
                AND entity_id=? ORDER BY created_at,event_id LIMIT ?""",
                (tenant_id,entity_type,entity_id,limit)).fetchall()
        result=[]
        for row in rows:
            item=dict(row)
            item["details"]=_decode(item.pop("details_json"))
            result.append(item)
        return result
