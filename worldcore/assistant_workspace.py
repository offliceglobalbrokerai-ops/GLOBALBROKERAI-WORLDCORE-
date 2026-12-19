"""Account-scoped personal and business planning workspace.

This module stores user-authored events and tasks. It does not claim to fetch
live transport data, read email, or run unattended background briefings.
Those capabilities require separately configured connectors and schedulers.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator


def _validate_datetime(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Datetime must be ISO 8601") from exc
    if parsed.tzinfo is None:
        raise ValueError("Datetime must include a UTC offset or timezone")
    return value


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    starts_at: str = Field(min_length=20, max_length=40)
    ends_at: str = Field(min_length=20, max_length=40)
    location: str | None = Field(default=None, max_length=500)
    notes: str = Field(default="", max_length=10_000)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def validate_times(cls, value: str) -> str:
        return _validate_datetime(value)

    def validate_order(self) -> None:
        start = datetime.fromisoformat(self.starts_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(self.ends_at.replace("Z", "+00:00"))
        if end <= start:
            raise ValueError("ends_at must be later than starts_at")


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    starts_at: str | None = Field(default=None, min_length=20, max_length=40)
    ends_at: str | None = Field(default=None, min_length=20, max_length=40)
    location: str | None = Field(default=None, max_length=500)
    notes: str | None = Field(default=None, max_length=10_000)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def validate_times(cls, value: str | None) -> str | None:
        return _validate_datetime(value) if value is not None else None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(default="", max_length=10_000)
    due_at: str | None = Field(default=None, min_length=20, max_length=40)
    priority: str = Field(default="normal", pattern="^(low|normal|high|urgent)$")

    @field_validator("due_at")
    @classmethod
    def validate_due_at(cls, value: str | None) -> str | None:
        return _validate_datetime(value) if value is not None else None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=10_000)
    due_at: str | None = Field(default=None, max_length=40)
    priority: str | None = Field(default=None, pattern="^(low|normal|high|urgent)$")
    status: str | None = Field(default=None, pattern="^(open|done)$")

    @field_validator("due_at")
    @classmethod
    def validate_due_at(cls, value: str | None) -> str | None:
        return _validate_datetime(value) if value else None


class PreferencesUpdate(BaseModel):
    locale: str = Field(default="en", min_length=2, max_length=35)
    timezone: str = Field(default="UTC", min_length=1, max_length=80)
    response_style: str = Field(default="concise", pattern="^(concise|detailed)$")
    morning_briefing_enabled: bool = True
    morning_briefing_time: str = Field(default="07:00", pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")


class AssistantWorkspaceStore:
    """SQLite persistence with strict account and workspace scoping."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS assistant_events (
                    event_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    starts_at TEXT NOT NULL,
                    ends_at TEXT NOT NULL,
                    location TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_assistant_events_scope_time
                ON assistant_events(user_id, workspace_id, starts_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS assistant_tasks (
                    task_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    workspace_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    due_at TEXT,
                    priority TEXT NOT NULL CHECK(priority IN ('low','normal','high','urgent')),
                    status TEXT NOT NULL CHECK(status IN ('open','done')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_assistant_tasks_scope_status
                ON assistant_tasks(user_id, workspace_id, status, due_at)
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS assistant_preferences (
                    user_id TEXT PRIMARY KEY,
                    locale TEXT NOT NULL DEFAULT 'en',
                    timezone TEXT NOT NULL DEFAULT 'UTC',
                    response_style TEXT NOT NULL DEFAULT 'concise',
                    morning_briefing_enabled INTEGER NOT NULL DEFAULT 1,
                    morning_briefing_time TEXT NOT NULL DEFAULT '07:00',
                    updated_at TEXT NOT NULL
                )
            """)

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def create_event(self, user_id: str, workspace_id: str, payload: EventCreate) -> dict[str, Any]:
        payload.validate_order()
        event_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO assistant_events
                (event_id,user_id,workspace_id,title,starts_at,ends_at,location,notes,created_at)
                VALUES (?,?,?,?,?,?,?,?,?)""",
                (event_id,user_id,workspace_id,payload.title,payload.starts_at,payload.ends_at,
                 payload.location,payload.notes,self._now()),
            )
            row = connection.execute(
                "SELECT * FROM assistant_events WHERE event_id = ?", (event_id,)
            ).fetchone()
        return dict(row)

    def list_events(self, user_id: str, workspace_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT * FROM assistant_events
                WHERE user_id = ? AND workspace_id = ?
                ORDER BY starts_at ASC LIMIT ?""",
                (user_id,workspace_id,limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_event(self, user_id: str, workspace_id: str, event_id: str,
                     changes: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"title", "starts_at", "ends_at", "location", "notes"}
        values = {key: value for key, value in changes.items() if key in allowed}
        if not values:
            with self._lock, self._connect() as connection:
                row = connection.execute(
                    "SELECT * FROM assistant_events WHERE event_id=? AND user_id=? AND workspace_id=?",
                    (event_id,user_id,workspace_id),
                ).fetchone()
            return dict(row) if row else None
        current = next((item for item in self.list_events(user_id,workspace_id,500)
                        if item["event_id"] == event_id), None)
        if current is None:
            return None
        merged = {**current, **values}
        start = datetime.fromisoformat(merged["starts_at"].replace("Z","+00:00"))
        end = datetime.fromisoformat(merged["ends_at"].replace("Z","+00:00"))
        if end <= start:
            raise ValueError("ends_at must be later than starts_at")
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self._lock, self._connect() as connection:
            connection.execute(
                f"UPDATE assistant_events SET {assignments} WHERE event_id=? AND user_id=? AND workspace_id=?",
                (*values.values(),event_id,user_id,workspace_id),
            )
            row = connection.execute(
                "SELECT * FROM assistant_events WHERE event_id=? AND user_id=? AND workspace_id=?",
                (event_id,user_id,workspace_id),
            ).fetchone()
        return dict(row) if row else None

    def delete_event(self, user_id: str, workspace_id: str, event_id: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM assistant_events WHERE event_id=? AND user_id=? AND workspace_id=?",
                (event_id,user_id,workspace_id),
            )
        return cursor.rowcount == 1

    def create_task(self, user_id: str, workspace_id: str, payload: TaskCreate) -> dict[str, Any]:
        task_id = str(uuid4())
        now = self._now()
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO assistant_tasks
                (task_id,user_id,workspace_id,title,description,due_at,priority,status,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,'open',?,?)""",
                (task_id,user_id,workspace_id,payload.title,payload.description,payload.due_at,
                 payload.priority,now,now),
            )
            row = connection.execute("SELECT * FROM assistant_tasks WHERE task_id=?", (task_id,)).fetchone()
        return dict(row)

    def list_tasks(self, user_id: str, workspace_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT * FROM assistant_tasks WHERE user_id=? AND workspace_id=?
                ORDER BY CASE priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1
                WHEN 'normal' THEN 2 ELSE 3 END, due_at IS NULL, due_at LIMIT ?""",
                (user_id,workspace_id,limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def update_task(self, user_id: str, workspace_id: str, task_id: str,
                    changes: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {"title", "description", "due_at", "priority", "status"}
        values = {key: value for key, value in changes.items() if key in allowed}
        if not values:
            with self._lock, self._connect() as connection:
                row = connection.execute(
                    "SELECT * FROM assistant_tasks WHERE task_id=? AND user_id=? AND workspace_id=?",
                    (task_id,user_id,workspace_id),
                ).fetchone()
            return dict(row) if row else None
        values["updated_at"] = self._now()
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self._lock, self._connect() as connection:
            connection.execute(
                f"UPDATE assistant_tasks SET {assignments} WHERE task_id=? AND user_id=? AND workspace_id=?",
                (*values.values(),task_id,user_id,workspace_id),
            )
            row = connection.execute(
                "SELECT * FROM assistant_tasks WHERE task_id=? AND user_id=? AND workspace_id=?",
                (task_id,user_id,workspace_id),
            ).fetchone()
        return dict(row) if row else None

    def delete_task(self, user_id: str, workspace_id: str, task_id: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM assistant_tasks WHERE task_id=? AND user_id=? AND workspace_id=?",
                (task_id,user_id,workspace_id),
            )
        return cursor.rowcount == 1

    def get_preferences(self, user_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM assistant_preferences WHERE user_id=?", (user_id,)
            ).fetchone()
            if row is None:
                connection.execute(
                    """INSERT INTO assistant_preferences
                    (user_id,updated_at) VALUES (?,?)""", (user_id,self._now())
                )
                row = connection.execute(
                    "SELECT * FROM assistant_preferences WHERE user_id=?", (user_id,)
                ).fetchone()
        result = dict(row)
        result["morning_briefing_enabled"] = bool(result["morning_briefing_enabled"])
        return result

    def update_preferences(self, user_id: str, payload: PreferencesUpdate) -> dict[str, Any]:
        values = payload.model_dump()
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO assistant_preferences
                (user_id,locale,timezone,response_style,morning_briefing_enabled,morning_briefing_time,updated_at)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET locale=excluded.locale, timezone=excluded.timezone,
                response_style=excluded.response_style, morning_briefing_enabled=excluded.morning_briefing_enabled,
                morning_briefing_time=excluded.morning_briefing_time, updated_at=excluded.updated_at""",
                (user_id,values["locale"],values["timezone"],values["response_style"],
                 int(values["morning_briefing_enabled"]),values["morning_briefing_time"],self._now()),
            )
        return self.get_preferences(user_id)


def _require_account(request: Request) -> dict[str, Any]:
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="Account bearer session required",
                            headers={"WWW-Authenticate": "Bearer"})
    user = request.app.state.auth_service.authenticate(token.strip())
    if user is None:
        raise HTTPException(status_code=401, detail="Account session is invalid or expired",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def _workspace(request: Request, user_id: str, organization_id: str | None,
               minimum_role: str = "viewer") -> str:
    if organization_id is None:
        return "personal"
    try:
        request.app.state.organization_access.require(organization_id, user_id, minimum_role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="Insufficient organization permissions") from exc
    return organization_id


def create_assistant_router() -> APIRouter:
    router = APIRouter(tags=["assistant-workspace"])

    @router.get("/personal/overview")
    def personal_overview(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        user_id = str(user["user_id"])
        store: AssistantWorkspaceStore = request.app.state.assistant_workspace_store
        return {
            "workspace": "personal",
            "events": store.list_events(user_id, "personal", limit),
            "tasks": store.list_tasks(user_id, "personal", limit),
            "preferences": store.get_preferences(user_id),
        }

    @router.get("/personal/events")
    def list_personal_events(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        return {"events": request.app.state.assistant_workspace_store.list_events(
            str(user["user_id"]), "personal", limit)}

    @router.post("/personal/events", status_code=201)
    def create_personal_event(payload: EventCreate, request: Request):
        user = _require_account(request)
        try:
            return request.app.state.assistant_workspace_store.create_event(
                str(user["user_id"]), "personal", payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.patch("/personal/events/{event_id}")
    def update_personal_event(event_id: str, payload: EventUpdate, request: Request):
        user = _require_account(request)
        try:
            result = request.app.state.assistant_workspace_store.update_event(
                str(user["user_id"]), "personal", event_id, payload.model_dump(exclude_unset=True))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return result

    @router.delete("/personal/events/{event_id}")
    def delete_personal_event(event_id: str, request: Request):
        user = _require_account(request)
        deleted = request.app.state.assistant_workspace_store.delete_event(
            str(user["user_id"]), "personal", event_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Event not found")
        return {"event_id": event_id, "deleted": True}

    @router.get("/personal/tasks")
    def list_personal_tasks(request: Request, limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        return {"tasks": request.app.state.assistant_workspace_store.list_tasks(
            str(user["user_id"]), "personal", limit)}

    @router.post("/personal/tasks", status_code=201)
    def create_personal_task(payload: TaskCreate, request: Request):
        user = _require_account(request)
        return request.app.state.assistant_workspace_store.create_task(
            str(user["user_id"]), "personal", payload)

    @router.patch("/personal/tasks/{task_id}")
    def update_personal_task(task_id: str, payload: TaskUpdate, request: Request):
        user = _require_account(request)
        result = request.app.state.assistant_workspace_store.update_task(
            str(user["user_id"]), "personal", task_id, payload.model_dump(exclude_unset=True))
        if result is None:
            raise HTTPException(status_code=404, detail="Task not found")
        return result

    @router.delete("/personal/tasks/{task_id}")
    def delete_personal_task(task_id: str, request: Request):
        user = _require_account(request)
        deleted = request.app.state.assistant_workspace_store.delete_task(
            str(user["user_id"]), "personal", task_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Task not found")
        return {"task_id": task_id, "deleted": True}

    @router.get("/personal/preferences")
    def get_personal_preferences(request: Request):
        user = _require_account(request)
        return request.app.state.assistant_workspace_store.get_preferences(str(user["user_id"]))

    @router.put("/personal/preferences")
    def update_personal_preferences(payload: PreferencesUpdate, request: Request):
        user = _require_account(request)
        return request.app.state.assistant_workspace_store.update_preferences(
            str(user["user_id"]), payload)

    @router.get("/business/overview")
    def business_overview(request: Request, organization_id: str,
                          limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        workspace_id = _workspace(request, str(user["user_id"]), organization_id)
        store: AssistantWorkspaceStore = request.app.state.assistant_workspace_store
        return {"workspace": "business", "organization_id": organization_id,
                "events": store.list_events(str(user["user_id"]), workspace_id, limit),
                "tasks": store.list_tasks(str(user["user_id"]), workspace_id, limit)}

    @router.get("/business/events")
    def list_business_events(request: Request, organization_id: str,
                             limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        workspace_id = _workspace(request, str(user["user_id"]), organization_id)
        return {"events": request.app.state.assistant_workspace_store.list_events(
            str(user["user_id"]), workspace_id, limit)}

    @router.post("/business/events", status_code=201)
    def create_business_event(payload: EventCreate, request: Request, organization_id: str):
        user = _require_account(request)
        workspace_id = _workspace(request, str(user["user_id"]), organization_id, "member")
        try:
            return request.app.state.assistant_workspace_store.create_event(
                str(user["user_id"]), workspace_id, payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @router.get("/business/tasks")
    def list_business_tasks(request: Request, organization_id: str,
                            limit: int = Query(default=100, ge=1, le=500)):
        user = _require_account(request)
        workspace_id = _workspace(request, str(user["user_id"]), organization_id)
        return {"tasks": request.app.state.assistant_workspace_store.list_tasks(
            str(user["user_id"]), workspace_id, limit)}

    @router.post("/business/tasks", status_code=201)
    def create_business_task(payload: TaskCreate, request: Request, organization_id: str):
        user = _require_account(request)
        workspace_id = _workspace(request, str(user["user_id"]), organization_id, "member")
        return request.app.state.assistant_workspace_store.create_task(
            str(user["user_id"]), workspace_id, payload)

    return router
