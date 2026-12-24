"""Persistent mission contracts and deny-by-default authorization for OMNIOGEN."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field


class MissionCreate(BaseModel):
    module_id: str = Field(min_length=1, max_length=128)
    purpose: str = Field(min_length=1, max_length=4000)
    capabilities: list[str] = Field(min_length=1, max_length=50)
    forbidden_actions: list[str] = Field(default_factory=list, max_length=50)
    expires_at: datetime
    max_steps: int = Field(default=8, ge=1, le=10000)
    max_cost_units: int = Field(default=0, ge=0, le=1_000_000)
    max_impact_units: int = Field(default=0, ge=0, le=1_000_000)


class MissionAuthorization(BaseModel):
    capability: str = Field(min_length=1, max_length=128)
    action: str = Field(min_length=1, max_length=200)
    steps: int = Field(default=1, ge=1, le=1000)
    cost_units: int = Field(default=0, ge=0, le=1_000_000)
    impact_units: int = Field(default=0, ge=0, le=1_000_000)


class MissionStore:
    """SQLite-backed contracts with atomic budget consumption."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = str(database_path)
        self.lock = RLock()
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS omniogen_execution_receipts (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    receipt_id TEXT NOT NULL UNIQUE,
                    tenant_id TEXT,
                    occurred_at TEXT NOT NULL,
                    mission_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    details TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS omniogen_missions (
                    mission_id TEXT PRIMARY KEY,
                    tenant_id TEXT,
                    module_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    capabilities TEXT NOT NULL,
                    forbidden_actions TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    max_steps INTEGER NOT NULL,
                    max_cost_units INTEGER NOT NULL,
                    max_impact_units INTEGER NOT NULL,
                    used_steps INTEGER NOT NULL DEFAULT 0,
                    used_cost_units INTEGER NOT NULL DEFAULT 0,
                    used_impact_units INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL CHECK(status IN ('active','revoked'))
                )
            """)
            receipt_columns = {row["name"] for row in db.execute("PRAGMA table_info(omniogen_execution_receipts)")}
            if "tenant_id" not in receipt_columns:
                db.execute("ALTER TABLE omniogen_execution_receipts ADD COLUMN tenant_id TEXT")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(omniogen_missions)")}
            if "tenant_id" not in columns:
                db.execute("ALTER TABLE omniogen_missions ADD COLUMN tenant_id TEXT")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _receipt_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _append_receipt(db: sqlite3.Connection, mission_id: str, event_type: str, actor_id: str, details: dict[str, Any], *, tenant_id: str | None = None) -> dict[str, Any]:
        previous = db.execute(
            "SELECT receipt_hash FROM omniogen_execution_receipts WHERE tenant_id IS ? ORDER BY sequence DESC LIMIT 1",
            (tenant_id,),
        ).fetchone()
        payload = {
            "receipt_id": str(uuid4()),
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "mission_id": mission_id,
            "event_type": event_type,
            "actor_id": actor_id,
            "details": details,
            "previous_hash": previous["receipt_hash"] if previous else "0" * 64,
        }
        if tenant_id is not None:
            payload["tenant_id"] = tenant_id
        receipt_hash = MissionStore._receipt_hash(payload)
        db.execute("""
            INSERT INTO omniogen_execution_receipts
            (receipt_id,tenant_id,occurred_at,mission_id,event_type,actor_id,details,previous_hash,receipt_hash)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, (payload["receipt_id"], tenant_id, payload["occurred_at"], mission_id, event_type, actor_id,
              json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
              payload["previous_hash"], receipt_hash))
        return {**payload, "receipt_hash": receipt_hash}

    def append_receipt(self, mission_id: str, event_type: str, actor_id: str, details: dict[str, Any], *, tenant_id: str | None = None) -> dict[str, Any]:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._append_receipt(db, mission_id, event_type, actor_id, details, tenant_id=tenant_id)

    def list_receipts(self, limit: int = 100, *, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self.lock, self._connect() as db:
            rows = db.execute("SELECT * FROM omniogen_execution_receipts WHERE tenant_id IS ? ORDER BY sequence DESC LIMIT ?", (tenant_id, max(1, min(limit, 500)))).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item["details"])
            result.append(item)
        return result

    def verify_receipts(self, *, tenant_id: str | None = None) -> dict[str, Any]:
        with self.lock, self._connect() as db:
            rows = db.execute("SELECT * FROM omniogen_execution_receipts WHERE tenant_id IS ? ORDER BY sequence ASC", (tenant_id,)).fetchall()
        previous_hash = "0" * 64
        for expected, row in enumerate(rows, start=1):
            if row["previous_hash"] != previous_hash:
                return {"valid": False, "checked": expected - 1, "broken_at": row["sequence"], "reason": "previous_hash_mismatch"}
            payload = {
                "receipt_id": row["receipt_id"], "occurred_at": row["occurred_at"],
                "mission_id": row["mission_id"], "event_type": row["event_type"],
                "actor_id": row["actor_id"], "details": json.loads(row["details"]),
                "previous_hash": row["previous_hash"],
            }
            if row["tenant_id"] is not None:
                payload["tenant_id"] = row["tenant_id"]
            calculated = MissionStore._receipt_hash(payload)
            if calculated != row["receipt_hash"]:
                return {"valid": False, "checked": expected - 1, "broken_at": row["sequence"], "reason": "receipt_hash_mismatch"}
            previous_hash = row["receipt_hash"]
        return {"valid": True, "checked": len(rows), "head_hash": previous_hash, "reason": None}

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        for key in ("capabilities", "forbidden_actions"):
            item[key] = json.loads(item[key])
        return item

    def create(self, payload: MissionCreate, *, tenant_id: str | None = None) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        expiry = payload.expires_at
        if expiry.tzinfo is None:
            raise ValueError("expires_at must include a timezone")
        if expiry <= now:
            raise ValueError("expires_at must be in the future")
        if len(set(payload.capabilities)) != len(payload.capabilities):
            raise ValueError("capabilities must be unique")
        mission_id = str(uuid4())
        values = (
            mission_id, tenant_id, payload.module_id, payload.purpose,
            json.dumps(sorted(payload.capabilities), separators=(",", ":")),
            json.dumps(sorted(set(payload.forbidden_actions)), separators=(",", ":")),
            expiry.astimezone(timezone.utc).isoformat(),
            payload.max_steps, payload.max_cost_units, payload.max_impact_units,
        )
        with self.lock, self._connect() as db:
            db.execute("""
                INSERT INTO omniogen_missions
                (mission_id,tenant_id,module_id,purpose,capabilities,forbidden_actions,expires_at,
                 max_steps,max_cost_units,max_impact_units,status)
                VALUES (?,?,?,?,?,?,?,?,?,?,'active')
            """, values)
            self._append_receipt(db, mission_id, "mission.created", payload.module_id, {
                "capabilities": sorted(payload.capabilities),
                "expires_at": expiry.astimezone(timezone.utc).isoformat(),
                "max_steps": payload.max_steps,
            }, tenant_id=tenant_id)
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
        return self._public(row)

    def get(self, mission_id: str, *, tenant_id: str | None = None) -> dict[str, Any] | None:
        with self.lock, self._connect() as db:
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=? AND tenant_id IS ?", (mission_id, tenant_id)).fetchone()
        return self._public(row) if row else None

    def list(self, *, tenant_id: str | None = None) -> list[dict[str, Any]]:
        with self.lock, self._connect() as db:
            rows = db.execute("SELECT * FROM omniogen_missions WHERE tenant_id IS ? ORDER BY rowid DESC LIMIT 200", (tenant_id,)).fetchall()
        return [self._public(row) for row in rows]

    def consume(self, mission_id: str, request: MissionAuthorization, *, tenant_id: str | None = None) -> dict[str, Any]:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=? AND tenant_id IS ?", (mission_id, tenant_id)).fetchone()
            if row is None:
                raise KeyError("mission contract not found")
            mission = self._public(row)
            if mission["status"] != "active":
                raise PermissionError("mission contract is not active")
            if datetime.fromisoformat(mission["expires_at"]) <= datetime.now(timezone.utc):
                raise PermissionError("mission contract expired")
            if request.capability not in mission["capabilities"]:
                raise PermissionError("capability is outside the mission contract")
            if request.action in mission["forbidden_actions"]:
                raise PermissionError("action is explicitly forbidden by the mission contract")
            next_steps = mission["used_steps"] + request.steps
            next_cost = mission["used_cost_units"] + request.cost_units
            next_impact = mission["used_impact_units"] + request.impact_units
            if next_steps > mission["max_steps"]:
                raise PermissionError("mission step budget exceeded")
            if next_cost > mission["max_cost_units"]:
                raise PermissionError("mission cost budget exceeded")
            if next_impact > mission["max_impact_units"]:
                raise PermissionError("mission impact budget exceeded")
            db.execute("""
                UPDATE omniogen_missions
                SET used_steps=?,used_cost_units=?,used_impact_units=?
                WHERE mission_id=? AND status='active'
            """, (next_steps, next_cost, next_impact, mission_id))
            updated = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
            self._append_receipt(db, mission_id, "action.authorized", mission["module_id"], {
                "action": request.action, "capability": request.capability,
                "steps": request.steps, "cost_units": request.cost_units,
                "impact_units": request.impact_units, "used_steps": next_steps,
                "used_cost_units": next_cost, "used_impact_units": next_impact,
            }, tenant_id=tenant_id)
        return self._public(updated)

    def revoke(self, mission_id: str, *, tenant_id: str | None = None) -> bool:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                "UPDATE omniogen_missions SET status='revoked' WHERE mission_id=? AND tenant_id IS ? AND status='active'",
                (mission_id, tenant_id),
            )
            if cursor.rowcount == 1:
                mission = db.execute("SELECT module_id FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
                self._append_receipt(db, mission_id, "mission.revoked", mission["module_id"], {}, tenant_id=tenant_id)
        return cursor.rowcount == 1


def create_mission_router(database_path: str | Path, kernel: Any, store: MissionStore | None = None) -> APIRouter:
    router = APIRouter(prefix="/omniogen/missions", tags=["omniogen"])
    store = store or MissionStore(database_path)

    @router.post("", status_code=201)
    def create_mission(payload: MissionCreate):
        module = kernel.registry.get(payload.module_id)
        if module is None or module.state.value != "enabled":
            raise HTTPException(status_code=409, detail="Mission owner module must be enabled")
        granted = set(kernel.list_capabilities(payload.module_id).get(payload.module_id, []))
        missing = sorted(set(payload.capabilities) - granted)
        if missing:
            raise HTTPException(status_code=403, detail={"message": "Requested capabilities are not granted", "missing": missing})
        try:
            mission = store.create(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        kernel.record_event("omniogen.mission.created", {"mission_id": mission["mission_id"], "module_id": mission["module_id"], "capabilities": mission["capabilities"]}, actor_id="omniogen")
        return mission

    @router.get("")
    def list_missions():
        return {"missions": store.list()}

    @router.get("/evidence")
    def list_execution_evidence(limit: int = 100):
        return {"receipts": store.list_receipts(limit), "verification": store.verify_receipts()}

    @router.get("/evidence/verify")
    def verify_execution_evidence():
        return store.verify_receipts()

    @router.get("/{mission_id}")
    def get_mission(mission_id: str):
        mission = store.get(mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        return mission

    @router.post("/{mission_id}/authorize")
    def authorize_mission_action(mission_id: str, payload: MissionAuthorization):
        mission = store.get(mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        try:
            kernel.require_capability(mission["module_id"], payload.capability)
            consumed = store.consume(mission_id, payload)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            store.append_receipt(mission_id, "action.denied", mission["module_id"], {
                "capability": payload.capability, "action": payload.action, "reason": str(exc),
            })
            kernel.record_event("omniogen.mission.denied", {"mission_id": mission_id, "capability": payload.capability, "action": payload.action, "reason": str(exc)}, actor_id=mission["module_id"])
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        kernel.record_event("omniogen.mission.authorized", {"mission_id": mission_id, "capability": payload.capability, "action": payload.action, "usage": {"steps": consumed["used_steps"], "cost_units": consumed["used_cost_units"], "impact_units": consumed["used_impact_units"]}}, actor_id=mission["module_id"])
        return {"authorized": True, "mission": consumed}

    @router.post("/{mission_id}/revoke")
    def revoke_mission(mission_id: str):
        mission = store.get(mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission contract not found")
        changed = store.revoke(mission_id)
        if changed:
            kernel.record_event("omniogen.mission.revoked", {"mission_id": mission_id}, actor_id="omniogen")
        return {"mission_id": mission_id, "revoked": changed}

    return router
