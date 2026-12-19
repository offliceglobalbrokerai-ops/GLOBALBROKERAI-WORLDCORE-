"""Tenant-scoped project and task management with immutable activity history.

Dates are ISO calendar dates. This module does not send notifications or execute
external integrations; it records due dates and explicit state transitions.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

_PROJECT_STATES = {"active", "on_hold", "completed", "archived"}
_TASK_STATES = {"open", "in_progress", "blocked", "completed", "cancelled"}


def _text(value: str, field: str, maximum: int, optional: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value and optional:
        return ""
    if not value or len(value) > maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} characters")
    return value


def _date(value: str | None, field: str) -> str | None:
    if value is None or value == "":
        return None
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be an ISO YYYY-MM-DD date") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must use YYYY-MM-DD format")
    return value


class ProjectWorkStore:
    """SQLite project/task store. Tenant IDs must come from trusted API context."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw = str(database_path)
        self._lock = RLock()
        self._memory = raw == ":memory:"
        self.database_path = (
            "file:worldcore_projects_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._memory else raw
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._memory else None
        if not self._memory:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10, uri=self._memory)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS work_projects (
                    project_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN ('active','on_hold','completed','archived')),
                    start_date TEXT, due_date TEXT, created_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    CHECK(due_date IS NULL OR start_date IS NULL OR due_date >= start_date)
                );
                CREATE INDEX IF NOT EXISTS idx_work_projects_tenant
                    ON work_projects(tenant_id,status,updated_at DESC);
                CREATE TABLE IF NOT EXISTS work_tasks (
                    task_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    project_id TEXT NOT NULL REFERENCES work_projects(project_id),
                    title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN ('open','in_progress','blocked','completed','cancelled')),
                    assignee_ref TEXT, due_date TEXT, created_by TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS work_task_dependencies (
                    dependency_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
                    task_id TEXT NOT NULL REFERENCES work_tasks(task_id),
                    depends_on_task_id TEXT NOT NULL REFERENCES work_tasks(task_id),
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(tenant_id,task_id,depends_on_task_id),
                    CHECK(task_id != depends_on_task_id)
                );
                CREATE INDEX IF NOT EXISTS idx_work_task_dependencies_task
                    ON work_task_dependencies(tenant_id,task_id);
                CREATE INDEX IF NOT EXISTS idx_work_task_dependencies_prerequisite
                    ON work_task_dependencies(tenant_id,depends_on_task_id);
                CREATE INDEX IF NOT EXISTS idx_work_tasks_tenant_project
                    ON work_tasks(tenant_id,project_id,status,due_date);
                CREATE TABLE IF NOT EXISTS work_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, tenant_id TEXT NOT NULL,
                    entity_type TEXT NOT NULL CHECK(entity_type IN ('project','task')),
                    entity_id TEXT NOT NULL, actor_id TEXT NOT NULL,
                    action TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_work_events_tenant_entity
                    ON work_events(tenant_id,entity_type,entity_id,event_id DESC);
                CREATE TABLE IF NOT EXISTS work_calendar_events (
                    event_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, project_id TEXT,
                    title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                    starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, location TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL CHECK(status IN ('scheduled','cancelled')),
                    created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    FOREIGN KEY(project_id) REFERENCES work_projects(project_id)
                );
                CREATE INDEX IF NOT EXISTS idx_work_calendar_tenant_time
                    ON work_calendar_events(tenant_id,starts_at,ends_at);
                CREATE TRIGGER IF NOT EXISTS work_events_no_update
                    BEFORE UPDATE ON work_events BEGIN SELECT RAISE(ABORT,'work events are append-only'); END;
                CREATE TRIGGER IF NOT EXISTS work_events_no_delete
                    BEFORE DELETE ON work_events BEGIN SELECT RAISE(ABORT,'work events are append-only'); END;
            """)

    @staticmethod
    def _record(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _event(db, tenant: str, kind: str, entity: str, actor: str, action: str, details: dict | None = None):
        db.execute(
            "INSERT INTO work_events(tenant_id,entity_type,entity_id,actor_id,action,details_json) VALUES(?,?,?,?,?,?)",
            (tenant, kind, entity, actor, action, json.dumps(details or {}, sort_keys=True)),
        )

    def create_project(self, *, tenant_id: str, actor_id: str, name: str,
                       description: str = "", start_date: str | None = None,
                       due_date: str | None = None) -> dict[str, Any]:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        title = _text(name, "Project name", 200)
        desc = _text(description, "Description", 5000, optional=True)
        start, due = _date(start_date, "start_date"), _date(due_date, "due_date")
        if start and due and due < start:
            raise ValueError("Project due_date cannot precede start_date")
        project_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO work_projects(project_id,tenant_id,name,description,status,start_date,due_date,created_by) VALUES(?,?,?,?,?,?,?,?)",
                (project_id, tenant, title, desc, "active", start, due, actor),
            )
            self._event(db, tenant, "project", project_id, actor, "project_created")
            row = db.execute("SELECT * FROM work_projects WHERE tenant_id=? AND project_id=?", (tenant, project_id)).fetchone()
        return self._record(row) or {}

    def list_projects(self, *, tenant_id: str, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if status is not None and status not in _PROJECT_STATES:
            raise ValueError("Invalid project status")
        sql = "SELECT * FROM work_projects WHERE tenant_id=?"
        args: list[Any] = [tenant_id]
        if status:
            sql += " AND status=?"; args.append(status)
        sql += " ORDER BY updated_at DESC LIMIT ?"; args.append(limit)
        with self._lock, self._connect() as db:
            return [self._record(row) or {} for row in db.execute(sql, args).fetchall()]

    def create_task(self, *, tenant_id: str, actor_id: str, project_id: str,
                    title: str, description: str = "", assignee_ref: str | None = None,
                    due_date: str | None = None) -> dict[str, Any] | None:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        project = _text(project_id, "Project ID", 100)
        task_title = _text(title, "Task title", 200)
        desc = _text(description, "Description", 5000, optional=True)
        assignee = _text(assignee_ref, "Assignee reference", 200) if assignee_ref is not None else None
        due = _date(due_date, "due_date")
        task_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM work_projects WHERE tenant_id=? AND project_id=? AND status!='archived'", (tenant, project)).fetchone() is None:
                return None
            db.execute(
                "INSERT INTO work_tasks(task_id,tenant_id,project_id,title,description,status,assignee_ref,due_date,created_by) VALUES(?,?,?,?,?,'open',?,?,?)",
                (task_id, tenant, project, task_title, desc, assignee, due, actor),
            )
            self._event(db, tenant, "task", task_id, actor, "task_created", {"project_id": project})
            row = db.execute("SELECT * FROM work_tasks WHERE tenant_id=? AND task_id=?", (tenant, task_id)).fetchone()
        return self._record(row)

    def list_tasks(self, *, tenant_id: str, project_id: str, status: str | None = None,
                   limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        if status is not None and status not in _TASK_STATES:
            raise ValueError("Invalid task status")
        sql = "SELECT * FROM work_tasks WHERE tenant_id=? AND project_id=?"
        args: list[Any] = [tenant_id, project_id]
        if status:
            sql += " AND status=?"; args.append(status)
        sql += " ORDER BY CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,due_date,created_at LIMIT ?"
        args.append(limit)
        with self._lock, self._connect() as db:
            if db.execute("SELECT 1 FROM work_projects WHERE tenant_id=? AND project_id=?", (tenant_id, project_id)).fetchone() is None:
                return []
            return [self._record(row) or {} for row in db.execute(sql, args).fetchall()]

    def update_task(self, *, tenant_id: str, actor_id: str, task_id: str,
                    expected_version: int, status: str | None = None,
                    assignee_ref: str | None = None, due_date: str | None = None) -> dict[str, Any] | None:
        if isinstance(expected_version, bool) or expected_version < 1:
            raise ValueError("expected_version must be positive")
        if status is None and assignee_ref is None and due_date is None:
            raise ValueError("At least one task field must be updated")
        if status is not None and status not in _TASK_STATES:
            raise ValueError("Invalid task status")
        assignee = _text(assignee_ref, "Assignee reference", 200) if assignee_ref is not None else None
        due = _date(due_date, "due_date") if due_date is not None else None
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM work_tasks WHERE tenant_id=? AND task_id=?", (tenant_id, task_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Task version conflict; reload before updating")
            new_status = status if status is not None else row["status"]
            if new_status == "completed" and row["status"] != "completed":
                pending = db.execute(
                    """SELECT COUNT(*) FROM work_task_dependencies d
                       JOIN work_tasks prerequisite
                         ON prerequisite.task_id=d.depends_on_task_id
                        AND prerequisite.tenant_id=d.tenant_id
                       WHERE d.tenant_id=? AND d.task_id=? AND prerequisite.status!='completed'""",
                    (tenant_id, task_id),
                ).fetchone()[0]
                if pending:
                    raise ValueError("Task cannot be completed while prerequisite tasks remain incomplete")
            new_assignee = assignee if assignee_ref is not None else row["assignee_ref"]
            new_due = due if due_date is not None else row["due_date"]
            db.execute(
                """UPDATE work_tasks SET status=?,assignee_ref=?,due_date=?,version=version+1,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE tenant_id=? AND task_id=? AND version=?""",
                (new_status,new_assignee,new_due,tenant_id,task_id,expected_version),
            )
            if db.total_changes == 0:
                raise ValueError("Task version conflict; reload before updating")
            self._event(db, tenant_id, "task", task_id, actor_id, "task_updated",
                        {"status":new_status,"assignee_ref":new_assignee,"due_date":new_due})
            updated = db.execute("SELECT * FROM work_tasks WHERE tenant_id=? AND task_id=?", (tenant_id, task_id)).fetchone()
        return self._record(updated)

    def add_task_dependency(self, *, tenant_id: str, actor_id: str,
                            task_id: str, depends_on_task_id: str) -> dict[str, Any] | None:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        task = _text(task_id, "Task ID", 100)
        prerequisite = _text(depends_on_task_id, "Prerequisite task ID", 100)
        if task == prerequisite:
            raise ValueError("A task cannot depend on itself")
        dependency_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(
                "SELECT project_id FROM work_tasks WHERE tenant_id=? AND task_id=?",
                (tenant, task),
            ).fetchone()
            required = db.execute(
                "SELECT project_id FROM work_tasks WHERE tenant_id=? AND task_id=?",
                (tenant, prerequisite),
            ).fetchone()
            if current is None or required is None:
                return None
            if current["project_id"] != required["project_id"]:
                raise ValueError("Task dependencies must belong to the same project")
            cycle = db.execute(
                """WITH RECURSIVE reachable(task_id) AS (
                       SELECT depends_on_task_id FROM work_task_dependencies
                        WHERE tenant_id=? AND task_id=?
                       UNION
                       SELECT d.depends_on_task_id FROM work_task_dependencies d
                         JOIN reachable r ON d.task_id=r.task_id
                        WHERE d.tenant_id=?
                   )
                   SELECT 1 FROM reachable WHERE task_id=? LIMIT 1""",
                (tenant, prerequisite, tenant, task),
            ).fetchone()
            if cycle is not None:
                raise ValueError("Task dependency would create a cycle")
            try:
                db.execute(
                    """INSERT INTO work_task_dependencies
                       (dependency_id,tenant_id,task_id,depends_on_task_id,created_by)
                       VALUES(?,?,?,?,?)""",
                    (dependency_id, tenant, task, prerequisite, actor),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Task dependency already exists") from exc
            self._event(db, tenant, "task", task, actor, "task_dependency_added",
                        {"depends_on_task_id": prerequisite})
            row = db.execute(
                """SELECT d.dependency_id,d.tenant_id,d.task_id,d.depends_on_task_id,
                          d.created_by,d.created_at,p.title AS prerequisite_title,
                          p.status AS prerequisite_status
                   FROM work_task_dependencies d
                   JOIN work_tasks p ON p.tenant_id=d.tenant_id
                                     AND p.task_id=d.depends_on_task_id
                   WHERE d.tenant_id=? AND d.dependency_id=?""",
                (tenant, dependency_id),
            ).fetchone()
        return self._record(row)

    def list_task_dependencies(self, *, tenant_id: str, task_id: str) -> list[dict[str, Any]]:
        tenant = _text(tenant_id, "Tenant ID", 200)
        task = _text(task_id, "Task ID", 100)
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT d.dependency_id,d.task_id,d.depends_on_task_id,d.created_by,
                          d.created_at,p.title AS prerequisite_title,
                          p.status AS prerequisite_status
                   FROM work_task_dependencies d
                   JOIN work_tasks p ON p.tenant_id=d.tenant_id
                                     AND p.task_id=d.depends_on_task_id
                   WHERE d.tenant_id=? AND d.task_id=?
                   ORDER BY d.created_at,d.dependency_id""",
                (tenant, task),
            ).fetchall()
        return [self._record(row) or {} for row in rows]

    def remove_task_dependency(self, *, tenant_id: str, actor_id: str,
                               task_id: str, depends_on_task_id: str) -> bool:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        task = _text(task_id, "Task ID", 100)
        prerequisite = _text(depends_on_task_id, "Prerequisite task ID", 100)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            deleted = db.execute(
                """DELETE FROM work_task_dependencies
                   WHERE tenant_id=? AND task_id=? AND depends_on_task_id=?""",
                (tenant, task, prerequisite),
            )
            if deleted.rowcount != 1:
                return False
            self._event(db, tenant, "task", task, actor, "task_dependency_removed",
                        {"depends_on_task_id": prerequisite})
        return True

    def audit_history(self, *, tenant_id: str, entity_type: str, entity_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if entity_type not in {"project", "task"} or not 1 <= limit <= 500:
            raise ValueError("Invalid audit query")
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM work_events WHERE tenant_id=? AND entity_type=? AND entity_id=? ORDER BY event_id DESC LIMIT ?",
                (tenant_id, entity_type, entity_id, limit),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row); item["details"] = json.loads(item.pop("details_json")); result.append(item)
        return result

    @staticmethod
    def _timestamp(value: str, field: str) -> str:
        from datetime import datetime
        if not isinstance(value, str) or len(value) > 40:
            raise ValueError(f"{field} must be an ISO-8601 timestamp")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{field} must include a timezone offset")
        return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")

    def create_calendar_event(self, *, tenant_id: str, actor_id: str, title: str,
                              starts_at: str, ends_at: str, description: str = "",
                              project_id: str | None = None, location: str = "") -> dict[str, Any] | None:
        tenant = _text(tenant_id, "Tenant ID", 200)
        actor = _text(actor_id, "Actor ID", 200)
        event_title = _text(title, "Event title", 200)
        start = self._timestamp(starts_at, "starts_at")
        end = self._timestamp(ends_at, "ends_at")
        from datetime import datetime
        if datetime.fromisoformat(end) <= datetime.fromisoformat(start):
            raise ValueError("ends_at must be later than starts_at")
        desc = _text(description, "Description", 5000, optional=True)
        place = _text(location, "Location", 300, optional=True)
        project = _text(project_id, "Project ID", 100) if project_id else None
        event_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if project and db.execute("SELECT 1 FROM work_projects WHERE tenant_id=? AND project_id=?", (tenant, project)).fetchone() is None:
                return None
            db.execute("""CREATE TABLE IF NOT EXISTS work_calendar_events (
                event_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, project_id TEXT,
                title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, location TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('scheduled','cancelled')),
                created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                FOREIGN KEY(project_id) REFERENCES work_projects(project_id))""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_work_calendar_tenant_time ON work_calendar_events(tenant_id,starts_at,ends_at)")
            db.execute("""INSERT INTO work_calendar_events
                (event_id,tenant_id,project_id,title,description,starts_at,ends_at,location,status,created_by)
                VALUES(?,?,?,?,?,?,?,?, 'scheduled',?)""",
                (event_id,tenant,project,event_title,desc,start,end,place,actor))
            self._event(db, tenant, "project", project or event_id, actor, "calendar_event_created", {"event_id":event_id,"starts_at":start,"ends_at":end})
            row = db.execute("SELECT * FROM work_calendar_events WHERE tenant_id=? AND event_id=?", (tenant,event_id)).fetchone()
        return self._record(row)

    def list_calendar_events(self, *, tenant_id: str, from_at: str, to_at: str, limit: int = 100) -> list[dict[str, Any]]:
        start, end = self._timestamp(from_at, "from_at"), self._timestamp(to_at, "to_at")
        from datetime import datetime
        if datetime.fromisoformat(end) <= datetime.fromisoformat(start):
            raise ValueError("to_at must be later than from_at")
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        with self._lock, self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS work_calendar_events (
                event_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, project_id TEXT,
                title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                starts_at TEXT NOT NULL, ends_at TEXT NOT NULL, location TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('scheduled','cancelled')),
                created_by TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                FOREIGN KEY(project_id) REFERENCES work_projects(project_id))""")
            rows = db.execute("""SELECT * FROM work_calendar_events
                WHERE tenant_id=? AND starts_at < ? AND ends_at > ?
                ORDER BY starts_at LIMIT ?""", (tenant,end,start,limit)).fetchall()
        return [self._record(row) or {} for row in rows]

    def update_calendar_event(self, *, tenant_id: str, actor_id: str, event_id: str,
                              expected_version: int, status: str) -> dict[str, Any] | None:
        if status not in {"scheduled","cancelled"}:
            raise ValueError("Invalid calendar event status")
        if isinstance(expected_version, bool) or expected_version < 1:
            raise ValueError("expected_version must be positive")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM work_calendar_events WHERE tenant_id=? AND event_id=?", (tenant_id,event_id)).fetchone()
            if row is None:
                return None
            if row["version"] != expected_version:
                raise ValueError("Calendar event version conflict; reload before updating")
            db.execute("""UPDATE work_calendar_events SET status=?,version=version+1
                WHERE tenant_id=? AND event_id=? AND version=?""", (status,tenant_id,event_id,expected_version))
            self._event(db, tenant_id, "project", row["project_id"] or event_id, actor_id,
                        "calendar_event_updated", {"event_id":event_id,"status":status})
            updated = db.execute("SELECT * FROM work_calendar_events WHERE tenant_id=? AND event_id=?", (tenant_id,event_id)).fetchone()
        return self._record(updated)
