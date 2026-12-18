"""Database-backed global jurisdiction RBAC bound to active authenticated accounts."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from uuid import uuid4
from threading import RLock
from typing import Any

ROLES = frozenset({"global_admin", "reviewer", "auditor"})


class JurisdictionAccessControl:
    """Global RBAC registry; organization roles never imply global jurisdiction access."""

    def __init__(self, database_path: str | Path, auth_store: Any) -> None:
        self.database_path = str(database_path)
        self.auth_store = auth_store
        self._lock = RLock()
        self._memory_uri = (
            "file:worldcore_jurisdiction_" + uuid4().hex + "?mode=memory&cache=shared"
            if self.database_path == ":memory:" else None
        )
        self._anchor_connection = (
            sqlite3.connect(self._memory_uri, timeout=10, uri=True)
            if self._memory_uri else None
        )
        self._closed = False
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_global_roles (
                user_id TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK(role IN ('global_admin','reviewer','auditor')),
                granted_by TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_global_role_audit (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id TEXT NOT NULL, subject_user_id TEXT NOT NULL,
                action TEXT NOT NULL, role TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_global_role_outbox (
                audit_event_id TEXT PRIMARY KEY, actor_id TEXT NOT NULL,
                event_type TEXT NOT NULL, payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                delivered_at TEXT
            )""")

    def _connect(self):
        if self._closed:
            raise RuntimeError("JurisdictionAccessControl is closed")
        target = self._memory_uri or self.database_path
        db = sqlite3.connect(target, timeout=10, uri=self._memory_uri is not None)
        db.row_factory = sqlite3.Row
        return db

    def close(self) -> None:
        """Release the in-memory database after all users of this store are finished."""
        with self._lock:
            if self._closed:
                return
            if self._anchor_connection is not None:
                self._anchor_connection.close()
                self._anchor_connection = None
            self._closed = True

    def _active_user(self, user_id: str) -> dict[str, Any]:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 200:
            raise ValueError("A valid account user ID is required")
        user = self.auth_store.get_user(user_id.strip())
        if user is None or not user.get("is_active"):
            raise ValueError("Global roles can only be assigned to active accounts")
        return user

    def seed_from_environment(self, *, admins: str = "", reviewers: str = "") -> dict[str, int]:
        """Idempotently import deployment bootstrap IDs; never overwrites existing roles."""
        seeded = {"global_admin": 0, "reviewer": 0}
        for role, raw in (("global_admin", admins), ("reviewer", reviewers)):
            for user_id in sorted({part.strip() for part in raw.split(",") if part.strip()}):
                self._active_user(user_id)
                with self._lock, self._connect() as db:
                    cur = db.execute(
                        "INSERT OR IGNORE INTO jurisdiction_global_roles(user_id,role,granted_by) VALUES(?,?,?)",
                        (user_id, role, "environment-bootstrap"),
                    )
                    if cur.rowcount:
                        self._queue_audit(db, "environment-bootstrap", user_id,
                                          "bootstrap_grant", role)
                        seeded[role] += 1
        return seeded

    def role(self, user_id: str) -> str | None:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 200:
            raise ValueError("A valid account user ID is required")
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT role FROM jurisdiction_global_roles WHERE user_id=?", (user_id,)
            ).fetchone()
        return row["role"] if row else None

    def require(self, user_id: str, *allowed_roles: str) -> str:
        self._active_user(user_id)
        role = self.role(user_id)
        if role not in allowed_roles:
            raise PermissionError("Global jurisdiction role required")
        return role or ""

    def grant(self, *, actor_id: str, subject_user_id: str, role: str) -> dict[str, Any]:
        self.require(actor_id, "global_admin")
        if role not in ROLES:
            raise ValueError("Unsupported global jurisdiction role")
        self._active_user(subject_user_id)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT role FROM jurisdiction_global_roles WHERE user_id=?",
                (subject_user_id,),
            ).fetchone()
            if existing and existing["role"] == "global_admin" and role != "global_admin":
                admins = db.execute(
                    "SELECT COUNT(*) FROM jurisdiction_global_roles WHERE role='global_admin'"
                ).fetchone()[0]
                if admins <= 1:
                    raise ValueError("At least one global administrator must remain")
            db.execute("""INSERT INTO jurisdiction_global_roles(user_id,role,granted_by)
                VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                role=excluded.role,granted_by=excluded.granted_by""",
                (subject_user_id, role, actor_id))
            db.execute("""INSERT INTO jurisdiction_global_role_audit
                (actor_id,subject_user_id,action,role) VALUES(?,?,?,?)""",
                (actor_id, subject_user_id, "role_granted_or_changed", role))
            self._queue_audit(db, actor_id, subject_user_id, "role_granted_or_changed", role)
            row = db.execute("SELECT * FROM jurisdiction_global_roles WHERE user_id=?",
                             (subject_user_id,)).fetchone()
        return dict(row)

    def revoke(self, *, actor_id: str, subject_user_id: str) -> bool:
        self.require(actor_id, "global_admin")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT role FROM jurisdiction_global_roles WHERE user_id=?",
                             (subject_user_id,)).fetchone()
            if row is None:
                return False
            if row["role"] == "global_admin":
                admins = db.execute(
                    "SELECT COUNT(*) FROM jurisdiction_global_roles WHERE role='global_admin'"
                ).fetchone()[0]
                if admins <= 1:
                    raise ValueError("At least one global administrator must remain")
            db.execute("DELETE FROM jurisdiction_global_roles WHERE user_id=?",
                       (subject_user_id,))
            db.execute("""INSERT INTO jurisdiction_global_role_audit
                (actor_id,subject_user_id,action,role) VALUES(?,?,?,?)""",
                (actor_id, subject_user_id, "role_revoked", row["role"]))
            self._queue_audit(db, actor_id, subject_user_id, "role_revoked", row["role"])
        return True

    def list_roles(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as db:
            rows = db.execute("""SELECT r.user_id,r.role,r.granted_by,r.created_at,
                u.email,u.display_name,u.is_active
                FROM jurisdiction_global_roles r
                JOIN users u ON u.user_id=r.user_id
                ORDER BY r.role,r.user_id""").fetchall()
        return [dict(row) for row in rows]

    def audit_history(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute("""SELECT * FROM jurisdiction_global_role_audit
                ORDER BY event_id DESC LIMIT ?""", (limit,)).fetchall()
        return [dict(row) for row in rows]


    @staticmethod
    def _queue_audit(db, actor_id: str, subject_user_id: str,
                     action: str, role: str) -> None:
        event_id = str(uuid4())
        payload = {"audit_event_id": event_id, "actor_id": actor_id,
                   "subject_user_id": subject_user_id, "action": action, "role": role}
        db.execute("""INSERT INTO jurisdiction_global_role_outbox
            (audit_event_id,actor_id,event_type,payload_json) VALUES(?,?,?,?)""",
            (event_id, actor_id, "jurisdiction_global_role.changed",
             json.dumps(payload, sort_keys=True, separators=(",", ":"))))

    def pending_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute("""SELECT * FROM jurisdiction_global_role_outbox
                WHERE delivered_at IS NULL ORDER BY created_at,audit_event_id LIMIT ?""",
                (limit,)).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def dispatch_audit_events(self, recorder, limit: int = 100) -> dict[str, int]:
        events = self.pending_audit_events(limit)
        delivered = 0
        for event in events:
            recorder(event["event_type"], event["payload"])
            with self._lock, self._connect() as db:
                db.execute("""UPDATE jurisdiction_global_role_outbox SET delivered_at=
                    strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE audit_event_id=? AND delivered_at IS NULL""",
                    (event["audit_event_id"],))
            delivered += 1
        return {"delivered": delivered, "remaining": len(self.pending_audit_events(limit))}
