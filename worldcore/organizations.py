"""Local SQLite organization and membership registry.

This is an identity-neutral data layer. It does not authenticate users or enforce
tenant isolation on existing application endpoints.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

ROLES = frozenset({"owner", "admin", "member", "viewer"})


class OrganizationStore:
    """Persist organizations and their role-bearing memberships in SQLite."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS organizations (
                    organization_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                );
                CREATE TABLE IF NOT EXISTS organization_members (
                    organization_id TEXT NOT NULL REFERENCES organizations(organization_id)
                        ON DELETE CASCADE,
                    user_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('owner', 'admin', 'member', 'viewer')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    PRIMARY KEY (organization_id, user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_org_members_user
                    ON organization_members(user_id, organization_id);
            """)

    def create_organization(self, *, name: str, created_by: str) -> dict[str, Any]:
        clean_name, user_id = name.strip(), created_by.strip()
        if not clean_name or len(clean_name) > 200:
            raise ValueError("Organization name must contain 1 to 200 characters")
        if not user_id or len(user_id) > 200:
            raise ValueError("Creator ID must contain 1 to 200 characters")
        organization_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT INTO organizations(organization_id, name, created_by) VALUES (?, ?, ?)",
                (organization_id, clean_name, user_id),
            )
            connection.execute(
                "INSERT INTO organization_members(organization_id, user_id, role) VALUES (?, ?, 'owner')",
                (organization_id, user_id),
            )
            row = connection.execute(
                "SELECT * FROM organizations WHERE organization_id = ?", (organization_id,)
            ).fetchone()
        return dict(row)

    def get_organization(self, organization_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM organizations WHERE organization_id = ?", (organization_id,)
            ).fetchone()
        return dict(row) if row else None

    def list_organizations(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            if user_id is None:
                rows = connection.execute(
                    "SELECT * FROM organizations ORDER BY created_at, organization_id"
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT o.* FROM organizations o
                       JOIN organization_members m USING (organization_id)
                       WHERE m.user_id = ? ORDER BY o.created_at, o.organization_id""",
                    (user_id,),
                ).fetchall()
        return [dict(row) for row in rows]

    def add_member(self, organization_id: str, user_id: str, role: str = "member") -> dict[str, Any]:
        clean_user = user_id.strip()
        if role not in ROLES or role == "owner":
            raise ValueError("New members may be admin, member, or viewer; transfer ownership separately")
        if not clean_user or len(clean_user) > 200:
            raise ValueError("User ID must contain 1 to 200 characters")
        with self._lock, self._connect() as connection:
            try:
                connection.execute(
                    "INSERT INTO organization_members(organization_id, user_id, role) VALUES (?, ?, ?)",
                    (organization_id, clean_user, role),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Organization does not exist or user is already a member") from exc
            row = connection.execute(
                "SELECT * FROM organization_members WHERE organization_id = ? AND user_id = ?",
                (organization_id, clean_user),
            ).fetchone()
        return dict(row)

    def list_members(self, organization_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT organization_id, user_id, role, created_at
                   FROM organization_members WHERE organization_id = ?
                   ORDER BY role, user_id""",
                (organization_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def set_member_role(self, organization_id: str, user_id: str, role: str) -> dict[str, Any]:
        if role not in ROLES:
            raise ValueError("Unknown organization role")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT role FROM organization_members WHERE organization_id = ? AND user_id = ?",
                (organization_id, user_id),
            ).fetchone()
            if current is None:
                raise KeyError("Organization membership not found")
            if current["role"] == "owner" and role != "owner":
                owners = connection.execute(
                    "SELECT COUNT(*) FROM organization_members WHERE organization_id = ? AND role = 'owner'",
                    (organization_id,),
                ).fetchone()[0]
                if owners <= 1:
                    raise ValueError("An organization must retain at least one owner")
            connection.execute(
                "UPDATE organization_members SET role = ? WHERE organization_id = ? AND user_id = ?",
                (role, organization_id, user_id),
            )
            row = connection.execute(
                "SELECT * FROM organization_members WHERE organization_id = ? AND user_id = ?",
                (organization_id, user_id),
            ).fetchone()
        return dict(row)


    def transfer_ownership(self, organization_id: str, current_owner_id: str, new_owner_id: str) -> dict[str, Any]:
        """Atomically transfer ownership and demote the previous owner to admin."""
        current_owner = current_owner_id.strip()
        new_owner = new_owner_id.strip()
        if not current_owner or not new_owner or current_owner == new_owner:
            raise ValueError("A different existing member must receive ownership")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            owner_row = connection.execute(
                "SELECT role FROM organization_members WHERE organization_id=? AND user_id=?",
                (organization_id, current_owner),
            ).fetchone()
            target_row = connection.execute(
                "SELECT role FROM organization_members WHERE organization_id=? AND user_id=?",
                (organization_id, new_owner),
            ).fetchone()
            if owner_row is None or owner_row["role"] != "owner":
                raise PermissionError("Only the current owner may transfer ownership")
            if target_row is None:
                raise KeyError("Target organization membership not found")
            connection.execute(
                "UPDATE organization_members SET role='admin' WHERE organization_id=? AND user_id=?",
                (organization_id, current_owner),
            )
            connection.execute(
                "UPDATE organization_members SET role='owner' WHERE organization_id=? AND user_id=?",
                (organization_id, new_owner),
            )
            row = connection.execute(
                "SELECT organization_id, user_id, role, created_at FROM organization_members WHERE organization_id=? AND user_id=?",
                (organization_id, new_owner),
            ).fetchone()
        return dict(row)

    def remove_member(self, organization_id: str, user_id: str) -> bool:
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT role FROM organization_members WHERE organization_id = ? AND user_id = ?",
                (organization_id, user_id),
            ).fetchone()
            if current is None:
                return False
            if current["role"] == "owner":
                owners = connection.execute(
                    "SELECT COUNT(*) FROM organization_members WHERE organization_id = ? AND role = 'owner'",
                    (organization_id,),
                ).fetchone()[0]
                if owners <= 1:
                    raise ValueError("Transfer ownership before removing the last owner")
            connection.execute(
                "DELETE FROM organization_members WHERE organization_id = ? AND user_id = ?",
                (organization_id, user_id),
            )
        return True
