"""Persistent platform-role registry with deny-by-default authorization.

Organization membership roles remain owned by OrganizationStore. This module owns
only platform-wide roles and permissions; it never infers platform authority from
an organization role.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any

_ROLE_ID = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_PERMISSION = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "platform_admin": frozenset({
        "platform.roles.read", "platform.roles.assign", "platform.roles.revoke",
        "platform.audit.read", "platform.policy.manage", "platform.settings.manage",
    }),
    "security_auditor": frozenset({
        "platform.roles.read", "platform.audit.read",
    }),
    "support_operator": frozenset({
        "platform.accounts.read", "platform.support.respond",
    }),
    "standard_user": frozenset({"account.self.read", "account.self.update"}),
    "service_identity": frozenset({"service.self.identify"}),
}


class PlatformRoleStore:
    """SQLite persistence for platform role assignments and immutable audit events."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS platform_role_assignments (
                    user_id TEXT NOT NULL,
                    role_id TEXT NOT NULL,
                    assigned_by TEXT NOT NULL,
                    assigned_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    PRIMARY KEY(user_id, role_id)
                );
                CREATE INDEX IF NOT EXISTS idx_platform_roles_user
                    ON platform_role_assignments(user_id, role_id);
                CREATE TABLE IF NOT EXISTS platform_role_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_user_id TEXT NOT NULL,
                    subject_user_id TEXT NOT NULL,
                    role_id TEXT NOT NULL,
                    action TEXT NOT NULL CHECK(action IN ('assigned','revoked','bootstrap')),
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_platform_role_audit_subject
                    ON platform_role_audit(subject_user_id, event_id DESC);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _validate_user(user_id: str) -> None:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 200:
            raise ValueError("A valid user ID is required")

    def roles_for(self, user_id: str) -> tuple[str, ...]:
        self._validate_user(user_id)
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT role_id FROM platform_role_assignments WHERE user_id=? ORDER BY role_id",
                (user_id,),
            ).fetchall()
        return tuple(row["role_id"] for row in rows)

    def has_role(self, user_id: str, role_id: str) -> bool:
        self._validate_user(user_id)
        with self._lock, self._connect() as db:
            return db.execute(
                "SELECT 1 FROM platform_role_assignments WHERE user_id=? AND role_id=?",
                (user_id, role_id),
            ).fetchone() is not None

    def assign(self, actor: str, subject: str, role_id: str, *, bootstrap: bool = False) -> bool:
        self._validate_user(actor)
        self._validate_user(subject)
        if role_id not in ROLE_PERMISSIONS:
            raise ValueError("Unknown platform role")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            admins = db.execute(
                "SELECT COUNT(*) FROM platform_role_assignments WHERE role_id='platform_admin'"
            ).fetchone()[0]
            if bootstrap:
                if admins != 0 or role_id != "platform_admin" or actor != subject:
                    raise PermissionError("One-time platform administrator bootstrap is not available")
                action = "bootstrap"
            else:
                if not db.execute(
                    "SELECT 1 FROM platform_role_assignments WHERE user_id=? AND role_id='platform_admin'",
                    (actor,),
                ).fetchone():
                    raise PermissionError("Platform administrator role required")
                action = "assigned"
            cur = db.execute(
                "INSERT OR IGNORE INTO platform_role_assignments(user_id,role_id,assigned_by) VALUES(?,?,?)",
                (subject, role_id, actor),
            )
            if cur.rowcount:
                db.execute(
                    "INSERT INTO platform_role_audit(actor_user_id,subject_user_id,role_id,action) VALUES(?,?,?,?)",
                    (actor, subject, role_id, action),
                )
            return cur.rowcount == 1

    def revoke(self, actor: str, subject: str, role_id: str) -> bool:
        self._validate_user(actor)
        self._validate_user(subject)
        if role_id not in ROLE_PERMISSIONS:
            raise ValueError("Unknown platform role")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "SELECT 1 FROM platform_role_assignments WHERE user_id=? AND role_id='platform_admin'",
                (actor,),
            ).fetchone():
                raise PermissionError("Platform administrator role required")
            exists = db.execute(
                "SELECT 1 FROM platform_role_assignments WHERE user_id=? AND role_id=?",
                (subject, role_id),
            ).fetchone()
            if not exists:
                return False
            if role_id == "platform_admin":
                count = db.execute(
                    "SELECT COUNT(*) FROM platform_role_assignments WHERE role_id='platform_admin'"
                ).fetchone()[0]
                if count <= 1:
                    raise ValueError("The last platform administrator cannot be revoked")
            db.execute(
                "DELETE FROM platform_role_assignments WHERE user_id=? AND role_id=?",
                (subject, role_id),
            )
            db.execute(
                "INSERT INTO platform_role_audit(actor_user_id,subject_user_id,role_id,action) VALUES(?,?,?,'revoked')",
                (actor, subject, role_id),
            )
            return True

    def audit_for(self, subject: str, limit: int = 100) -> list[dict[str, Any]]:
        self._validate_user(subject)
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("Audit limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT event_id,actor_user_id,subject_user_id,role_id,action,created_at
                   FROM platform_role_audit WHERE subject_user_id=?
                   ORDER BY event_id DESC LIMIT ?""",
                (subject, limit),
            ).fetchall()
        return [dict(row) for row in rows]


class PlatformRoleService:
    """Platform role administration; organization roles never imply platform roles."""

    def __init__(self, store: PlatformRoleStore) -> None:
        self.store = store

    def bootstrap_first_admin(self, user_id: str) -> bool:
        """Trusted installation-only operation; do not expose as a public API route."""
        return self.store.assign(user_id, user_id, "platform_admin", bootstrap=True)

    def assign_role(self, actor_user_id: str, subject_user_id: str, role_id: str) -> bool:
        return self.store.assign(actor_user_id, subject_user_id, role_id)

    def revoke_role(self, actor_user_id: str, subject_user_id: str, role_id: str) -> bool:
        return self.store.revoke(actor_user_id, subject_user_id, role_id)

    def roles_for(self, user_id: str) -> tuple[str, ...]:
        return self.store.roles_for(user_id)

    def permissions_for(self, user_id: str) -> frozenset[str]:
        permissions: set[str] = set()
        for role_id in self.roles_for(user_id):
            permissions.update(ROLE_PERMISSIONS[role_id])
        return frozenset(permissions)

    def is_allowed(self, user_id: str, permission: str) -> bool:
        if not isinstance(permission, str) or len(permission) > 128:
            return False
        if not _PERMISSION.fullmatch(permission):
            return False
        return permission in self.permissions_for(user_id)

    def require(self, user_id: str, permission: str) -> None:
        if not self.is_allowed(user_id, permission):
            raise PermissionError("Platform permission denied")

    def audit_for(self, actor_user_id: str, subject_user_id: str, limit: int = 100):
        self.require(actor_user_id, "platform.audit.read")
        return self.store.audit_for(subject_user_id, limit)
