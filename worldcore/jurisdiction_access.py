"""Database-backed global jurisdiction RBAC bound to active authenticated accounts."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

ROLES = frozenset({"global_admin", "reviewer", "auditor"})


class JurisdictionAccessControl:
    """Global RBAC registry; organization roles never imply global jurisdiction access."""

    def __init__(self, database_path: str | Path, auth_store: Any) -> None:
        self.database_path = str(database_path)
        self.auth_store = auth_store
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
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

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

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
                with self._connect() as db:
                    cur = db.execute(
                        "INSERT OR IGNORE INTO jurisdiction_global_roles(user_id,role,granted_by) VALUES(?,?,?)",
                        (user_id, role, "environment-bootstrap"),
                    )
                    if cur.rowcount:
                        db.execute(
                            "INSERT INTO jurisdiction_global_role_audit(actor_id,subject_user_id,action,role) VALUES(?,?,?,?)",
                            ("environment-bootstrap", user_id, "bootstrap_grant", role),
                        )
                        seeded[role] += 1
        return seeded

    def role(self, user_id: str) -> str | None:
        self._active_user(user_id)
        with self._connect() as db:
            row = db.execute(
                "SELECT role FROM jurisdiction_global_roles WHERE user_id=?", (user_id,)
            ).fetchone()
        return row["role"] if row else None

    def require(self, user_id: str, *allowed_roles: str) -> str:
        role = self.role(user_id)
        if role not in allowed_roles:
            raise PermissionError("Global jurisdiction role required")
        return role or ""

    def grant(self, *, actor_id: str, subject_user_id: str, role: str) -> dict[str, Any]:
        self.require(actor_id, "global_admin")
        if role not in ROLES:
            raise ValueError("Unsupported global jurisdiction role")
        self._active_user(subject_user_id)
        with self._connect() as db:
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
            row = db.execute("SELECT * FROM jurisdiction_global_roles WHERE user_id=?",
                             (subject_user_id,)).fetchone()
        return dict(row)

    def revoke(self, *, actor_id: str, subject_user_id: str) -> bool:
        self.require(actor_id, "global_admin")
        with self._connect() as db:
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
        return True

    def list_roles(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("""SELECT r.user_id,r.role,r.granted_by,r.created_at,
                u.email,u.display_name,u.is_active
                FROM jurisdiction_global_roles r
                JOIN users u ON u.user_id=r.user_id
                ORDER BY r.role,r.user_id""").fetchall()
        return [dict(row) for row in rows]

    def audit_history(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute("""SELECT * FROM jurisdiction_global_role_audit
                ORDER BY event_id DESC LIMIT ?""", (limit,)).fetchall()
        return [dict(row) for row in rows]
