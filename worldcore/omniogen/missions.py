"""Persistent mission contracts and deny-by-default authorization for OMNIOGEN."""

from __future__ import annotations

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
                CREATE TABLE IF NOT EXISTS omniogen_missions (
                    mission_id TEXT PRIMARY KEY,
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

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        for key in ("capabilities", "forbidden_actions"):
            item[key] = json.loads(item[key])
        return item

    def create(self, payload: MissionCreate) -> dict[str, Any]:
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
            mission_id, payload.module_id, payload.purpose,
            json.dumps(sorted(payload.capabilities), separators=(",", ":")),
            json.dumps(sorted(set(payload.forbidden_actions)), separators=(",", ":")),
            expiry.astimezone(timezone.utc).isoformat(),
            payload.max_steps, payload.max_cost_units, payload.max_impact_units,
        )
        with self.lock, self._connect() as db:
            db.execute("""
                INSERT INTO omniogen_missions
                (mission_id,module_id,purpose,capabilities,forbidden_actions,expires_at,
                 max_steps,max_cost_units,max_impact_units,status)
                VALUES (?,?,?,?,?,?,?,?,?,'active')
            """, values)
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
        return self._public(row)

    def get(self, mission_id: str) -> dict[str, Any] | None:
        with self.lock, self._connect() as db:
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
        return self._public(row) if row else None

    def list(self) -> list[dict[str, Any]]:
        with self.lock, self._connect() as db:
            rows = db.execute("SELECT * FROM omniogen_missions ORDER BY rowid DESC LIMIT 200").fetchall()
        return [self._public(row) for row in rows]

    def consume(self, mission_id: str, request: MissionAuthorization) -> dict[str, Any]:
        with self.lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM omniogen_missions WHERE mission_id=?", (mission_id,)).fetchone()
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
        return self._public(updated)

    def revoke(self, mission_id: str) -> bool:
        with self.lock, self._connect() as db:
            cursor = db.execute(
                "UPDATE omniogen_missions SET status='revoked' WHERE mission_id=? AND status='active'",
                (mission_id,),
            )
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
