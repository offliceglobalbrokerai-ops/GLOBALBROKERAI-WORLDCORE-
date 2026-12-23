"""Durable, tenant-aware capability permission engine.

This is an application authorization layer, not an operating-system sandbox.
All decisions fail closed; explicit deny rules override matching allow rules.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Literal

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_EFFECTS = {"allow", "deny"}


def _identifier(value: str, field: str) -> str:
    if not isinstance(value, str) or len(value) > 160 or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{field} must be a valid lowercase identifier")
    return value


def _scope_id(value: str, field: str) -> str:
    # User and tenant identifiers may be UUIDs, including values starting with digits.
    if (
        not isinstance(value, str) or not value or len(value) > 160
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", value)
    ):
        raise ValueError(f"{field} must be a valid identifier")
    return value


class ModulePermissionStore:
    """SQLite persistence and append-only decision audit for capability grants."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self.db() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS module_permission_grants (
                    grant_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    module_id TEXT NOT NULL,
                    principal_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    tenant_id TEXT,
                    effect TEXT NOT NULL CHECK(effect IN ('allow','deny')),
                    granted_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER,
                    revoked_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_module_permission_lookup
                  ON module_permission_grants(module_id,principal_id,capability,tenant_id,revoked_at);
                CREATE TABLE IF NOT EXISTS module_permission_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    grant_id INTEGER,
                    event_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    principal_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    tenant_id TEXT,
                    effect TEXT,
                    occurred_at INTEGER NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_module_permission_audit
                  ON module_permission_audit(module_id,event_id DESC);
            """)

    def db(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def grant(
        self, *, module_id: str, principal_id: str, capability: str,
        actor_id: str, tenant_id: str | None, effect: str, expires_at: int | None,
    ) -> int:
        now = int(time.time())
        with self.db() as connection:
            cursor = connection.execute(
                """INSERT INTO module_permission_grants
                   (module_id,principal_id,capability,tenant_id,effect,granted_by,created_at,expires_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (module_id, principal_id, capability, tenant_id, effect, actor_id, now, expires_at),
            )
            grant_id = int(cursor.lastrowid)
            connection.execute(
                """INSERT INTO module_permission_audit
                   (grant_id,event_type,actor_id,module_id,principal_id,capability,tenant_id,effect,occurred_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (grant_id, "grant.created", actor_id, module_id, principal_id, capability,
                 tenant_id, effect, now),
            )
            return grant_id

    def revoke(self, grant_id: int, actor_id: str) -> bool:
        now = int(time.time())
        with self.db() as connection:
            row = connection.execute(
                "SELECT * FROM module_permission_grants WHERE grant_id=? AND revoked_at IS NULL",
                (grant_id,),
            ).fetchone()
            if row is None:
                return False
            connection.execute(
                "UPDATE module_permission_grants SET revoked_at=? WHERE grant_id=? AND revoked_at IS NULL",
                (now, grant_id),
            )
            connection.execute(
                """INSERT INTO module_permission_audit
                   (grant_id,event_type,actor_id,module_id,principal_id,capability,tenant_id,effect,occurred_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (grant_id, "grant.revoked", actor_id, row["module_id"], row["principal_id"],
                 row["capability"], row["tenant_id"], row["effect"], now),
            )
            return True

    def matching(self, module_id: str, principal_id: str, capability: str, tenant_id: str | None, now: int):
        with self.db() as connection:
            return connection.execute(
                """SELECT effect FROM module_permission_grants
                   WHERE module_id=? AND principal_id=? AND capability=?
                     AND tenant_id IS ? AND revoked_at IS NULL
                     AND (expires_at IS NULL OR expires_at>?)""",
                (module_id, principal_id, capability, tenant_id, now),
            ).fetchall()

    def list_grants(self, module_id: str | None = None) -> list[dict[str, object]]:
        with self.db() as connection:
            if module_id is None:
                rows = connection.execute(
                    "SELECT * FROM module_permission_grants ORDER BY grant_id"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM module_permission_grants WHERE module_id=? ORDER BY grant_id",
                    (module_id,),
                ).fetchall()
            return [dict(row) for row in rows]

    def audit(self, module_id: str, limit: int = 100) -> list[dict[str, object]]:
        with self.db() as connection:
            rows = connection.execute(
                "SELECT * FROM module_permission_audit WHERE module_id=? ORDER BY event_id DESC LIMIT ?",
                (module_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]


class ModulePermissionService:
    """Deny-by-default capability evaluation with tenant and expiry binding."""

    def __init__(self, store: ModulePermissionStore):
        self.store = store

    def grant(
        self, *, module_id: str, principal_id: str, capability: str,
        actor_id: str, tenant_id: str | None = None,
        effect: Literal["allow", "deny"] = "allow",
        expires_at: int | None = None,
    ) -> int:
        _identifier(module_id, "module_id")
        _scope_id(principal_id, "principal_id")
        _identifier(capability, "capability")
        _scope_id(actor_id, "actor_id")
        if tenant_id is not None:
            _scope_id(tenant_id, "tenant_id")
        if effect not in _EFFECTS:
            raise ValueError("effect must be allow or deny")
        if expires_at is not None and (
            isinstance(expires_at, bool) or not isinstance(expires_at, int)
            or expires_at <= int(time.time())
        ):
            raise ValueError("expires_at must be a future Unix timestamp")
        return self.store.grant(
            module_id=module_id, principal_id=principal_id, capability=capability,
            actor_id=actor_id, tenant_id=tenant_id, effect=effect, expires_at=expires_at,
        )

    def revoke(self, grant_id: int, actor_id: str) -> bool:
        if isinstance(grant_id, bool) or not isinstance(grant_id, int) or grant_id <= 0:
            raise ValueError("grant_id must be a positive integer")
        _identifier(actor_id, "actor_id")
        return self.store.revoke(grant_id, actor_id)

    def is_allowed(
        self, *, module_id: str, principal_id: str, capability: str,
        tenant_id: str | None = None, now: int | None = None,
    ) -> bool:
        try:
            _identifier(module_id, "module_id")
            _identifier(principal_id, "principal_id")
            _identifier(capability, "capability")
            if tenant_id is not None:
                _identifier(tenant_id, "tenant_id")
            instant = int(time.time()) if now is None else now
            if isinstance(instant, bool) or not isinstance(instant, int):
                return False
            rows = self.store.matching(module_id, principal_id, capability, tenant_id, instant)
            effects = {row["effect"] for row in rows}
            return "allow" in effects and "deny" not in effects
        except (TypeError, ValueError):
            return False

    def require(self, **scope: object) -> None:
        if not self.is_allowed(**scope):
            raise PermissionError("Module capability denied")

    def list_grants(self, module_id: str | None = None) -> list[dict[str, object]]:
        if module_id is not None:
            _identifier(module_id, "module_id")
        return self.store.list_grants(module_id)

    def audit(self, module_id: str, limit: int = 100) -> list[dict[str, object]]:
        _identifier(module_id, "module_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        return self.store.audit(module_id, limit)
