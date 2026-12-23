"""Organization-scoped plugin declarations and permission grants.

This store contains metadata only. It does not install packages, execute plugin
code, or grant access to the process-wide plugin runtime.
"""
from __future__ import annotations

import math
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")


class TenantPluginStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self, *, timeout_seconds: float = 10.0) -> sqlite3.Connection:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds < 0
            or timeout_seconds > 60
        ):
            raise ValueError("database timeout must be between 0 and 60 seconds")
        db = sqlite3.connect(self.database_path, timeout=float(timeout_seconds))
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            # Keep table creation, indexes and legacy-column upgrades atomic.
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugins (
                tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL, version TEXT NOT NULL,
                description TEXT NOT NULL, permissions TEXT NOT NULL,
                created_by TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, plugin_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_grants (
                tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL, permission TEXT NOT NULL,
                granted_by TEXT NOT NULL, granted_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, plugin_id, permission),
                FOREIGN KEY (tenant_id, plugin_id) REFERENCES tenant_plugins(tenant_id, plugin_id)
                ON DELETE CASCADE)""")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_audit (
                event_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL,
                action TEXT NOT NULL, permission TEXT, actor_id TEXT NOT NULL, occurred_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tenant_plugin_audit ON tenant_plugin_audit(tenant_id, occurred_at)")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_execution_epochs (
                tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL,
                generation INTEGER NOT NULL CHECK (generation >= 0),
                PRIMARY KEY (tenant_id, plugin_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS tenant_plugin_executions (
                execution_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, plugin_id TEXT NOT NULL,
                pid INTEGER NOT NULL, process_group INTEGER NOT NULL,
                start_ticks INTEGER NOT NULL, uid INTEGER NOT NULL,
                owner_pid INTEGER NOT NULL, owner_start_ticks INTEGER NOT NULL,
                owner_uid INTEGER NOT NULL,
                machine_id TEXT NOT NULL, boot_id TEXT NOT NULL,
                generation INTEGER NOT NULL CHECK (generation >= 0),
                started_at TEXT NOT NULL)""")
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_tenant_plugin_executions "
                "ON tenant_plugin_executions(machine_id, boot_id)"
            )
            execution_columns = {
                row["name"] for row in db.execute(
                    "PRAGMA table_info(tenant_plugin_executions)"
                ).fetchall()
            }
            for column in ("owner_pid", "owner_start_ticks", "owner_uid"):
                if column not in execution_columns:
                    db.execute(
                        f"ALTER TABLE tenant_plugin_executions ADD COLUMN {column} INTEGER"
                    )

    @staticmethod
    def _now() -> str:
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _audit(db: sqlite3.Connection, tenant_id: str, plugin_id: str, action: str, permission: str | None, actor_id: str) -> None:
        db.execute("INSERT INTO tenant_plugin_audit VALUES (?,?,?,?,?,?,?)",
                   (str(uuid4()), tenant_id, plugin_id, action, permission, actor_id, TenantPluginStore._now()))

    def register(self, tenant_id: str, plugin_id: str, version: str, description: str, permissions: list[str], actor_id: str) -> dict[str, Any]:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or len(tenant_id) > 200
            or not isinstance(actor_id, str) or not actor_id.strip()
            or len(actor_id) > 200
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
        ):
            raise ValueError("tenant, actor and valid lowercase plugin_id are required")
        if (
            not isinstance(version, str) or not version.strip() or len(version) > 100
            or not isinstance(description, str) or len(description) > 500
        ):
            raise ValueError("invalid version or description")
        if (
            not isinstance(permissions, list)
            or len(permissions) > 50
            or any(not isinstance(p, str) or not _IDENTIFIER.fullmatch(p) for p in permissions)
            or len(set(permissions)) != len(permissions)
        ):
            raise ValueError("permissions must be unique lowercase capability identifiers")
        with self._connect() as db:
            try:
                db.execute("INSERT INTO tenant_plugins VALUES (?,?,?,?,?,?,?)",
                           (tenant_id, plugin_id, version, description, ",".join(sorted(permissions)), actor_id, self._now()))
            except sqlite3.IntegrityError as exc:
                raise ValueError("plugin already registered in this organization") from exc
            self._audit(db, tenant_id, plugin_id, "registered", None, actor_id)
        return self.get(tenant_id, plugin_id)  # type: ignore[return-value]

    def get(self, tenant_id: str, plugin_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenant_plugins WHERE tenant_id=? AND plugin_id=?", (tenant_id, plugin_id)).fetchone()
            if row is None:
                return None
            grants = db.execute("SELECT permission FROM tenant_plugin_grants WHERE tenant_id=? AND plugin_id=? ORDER BY permission", (tenant_id, plugin_id)).fetchall()
        return {**dict(row), "permissions": [p for p in row["permissions"].split(",") if p],
                "granted_permissions": [g["permission"] for g in grants], "state": "metadata_only"}

    def list_plugins(self, tenant_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            ids = db.execute("SELECT plugin_id FROM tenant_plugins WHERE tenant_id=? ORDER BY plugin_id", (tenant_id,)).fetchall()
        return [self.get(tenant_id, row["plugin_id"]) for row in ids]  # type: ignore[list-item]

    def grant(self, tenant_id: str, plugin_id: str, permission: str, actor_id: str) -> dict[str, Any]:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(actor_id, str) or not actor_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
            or not isinstance(permission, str) or not _IDENTIFIER.fullmatch(permission)
        ):
            raise ValueError("invalid permission identifier")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT permissions FROM tenant_plugins WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
            if row is None:
                raise KeyError("Plugin not found")
            if permission not in row["permissions"].split(","):
                raise ValueError("permission is not declared in plugin manifest")
            cursor = db.execute(
                "INSERT OR IGNORE INTO tenant_plugin_grants VALUES (?,?,?,?,?)",
                (tenant_id, plugin_id, permission, actor_id, self._now()),
            )
            if cursor.rowcount:
                self._audit(db, tenant_id, plugin_id, "permission_granted", permission, actor_id)
        return self.get(tenant_id, plugin_id)  # type: ignore[return-value]

    def revoke(self, tenant_id: str, plugin_id: str, permission: str, actor_id: str) -> dict[str, Any]:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(actor_id, str) or not actor_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
            or not isinstance(permission, str) or not _IDENTIFIER.fullmatch(permission)
        ):
            raise ValueError("tenant, actor, plugin and permission identifiers are required")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            declaration = db.execute(
                "SELECT permissions FROM tenant_plugins WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
            if declaration is None:
                raise KeyError("Plugin not found")
            if permission not in declaration["permissions"].split(","):
                raise ValueError("permission is not declared in plugin manifest")
            cursor = db.execute(
                "DELETE FROM tenant_plugin_grants WHERE tenant_id=? AND plugin_id=? AND permission=?",
                (tenant_id, plugin_id, permission),
            )
            if cursor.rowcount:
                db.execute(
                    """INSERT INTO tenant_plugin_execution_epochs
                       (tenant_id, plugin_id, generation) VALUES (?, ?, 1)
                       ON CONFLICT(tenant_id, plugin_id)
                       DO UPDATE SET generation = generation + 1""",
                    (tenant_id, plugin_id),
                )
                self._audit(db, tenant_id, plugin_id, "permission_revoked", permission, actor_id)
        return self.get(tenant_id, plugin_id)  # type: ignore[return-value]

    @contextmanager
    def execution_launch_guard(
        self, tenant_id: str, plugin_id: str, permission: str,
        expected_generation: int,
    ) -> Iterator[sqlite3.Connection]:
        """Serialize process creation and durable registration against revocation.

        The SQLite write reservation is held only across the process-launch
        callback. Revocation therefore linearizes either before launch (DENY)
        or after the process has been registered by the local supervisor.
        """
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
            or not isinstance(permission, str) or not _IDENTIFIER.fullmatch(permission)
            or isinstance(expected_generation, bool)
            or not isinstance(expected_generation, int) or expected_generation < 0
        ):
            raise ValueError("invalid execution launch guard identity or generation")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            epoch = db.execute(
                "SELECT generation FROM tenant_plugin_execution_epochs "
                "WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
            current_generation = int(epoch["generation"]) if epoch is not None else 0
            grant = db.execute(
                "SELECT 1 FROM tenant_plugin_grants "
                "WHERE tenant_id=? AND plugin_id=? AND permission=?",
                (tenant_id, plugin_id, permission),
            ).fetchone()
            if current_generation != expected_generation or grant is None:
                raise PermissionError("plugin launch authorization was revoked or superseded")
            yield db


    def is_execution_authorized(
        self, tenant_id: str, plugin_id: str, permission: str,
        expected_generation: int,
    ) -> bool:
        """Read the durable grant and epoch used by a running process monitor."""
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
            or not isinstance(permission, str) or not _IDENTIFIER.fullmatch(permission)
            or isinstance(expected_generation, bool)
            or not isinstance(expected_generation, int) or expected_generation < 0
        ):
            raise ValueError("invalid execution authorization identity or generation")
        # A running process must not block for the store's general 10-second
        # writer timeout when checking revocation. Lock contention is treated as
        # an authorization outage by the supervisor and therefore fails closed.
        with self._connect(timeout_seconds=0.2) as db:
            epoch = db.execute(
                "SELECT generation FROM tenant_plugin_execution_epochs "
                "WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
            grant = db.execute(
                "SELECT 1 FROM tenant_plugin_grants "
                "WHERE tenant_id=? AND plugin_id=? AND permission=?",
                (tenant_id, plugin_id, permission),
            ).fetchone()
        current_generation = int(epoch["generation"]) if epoch is not None else 0
        return current_generation == expected_generation and grant is not None

    def register_execution(
        self, *, execution_id: str, tenant_id: str, plugin_id: str,
        pid: int, process_group: int, start_ticks: int, uid: int,
        owner_pid: int, owner_start_ticks: int, owner_uid: int,
        machine_id: str, boot_id: str, permission: str, generation: int,
        db: sqlite3.Connection | None = None,
    ) -> None:
        values = (execution_id, tenant_id, plugin_id, machine_id, boot_id, permission)
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError("execution identity fields are required")
        if (
            not _IDENTIFIER.fullmatch(plugin_id)
            or not _IDENTIFIER.fullmatch(permission)
            or any(isinstance(value, bool) or not isinstance(value, int) or value < 0
                   for value in (
                       pid, process_group, start_ticks, uid,
                       owner_pid, owner_start_ticks, owner_uid, generation
                   ))
            or pid == 0 or owner_pid == 0 or process_group != pid
        ):
            raise ValueError("invalid operating-system process identity")

        def insert(connection: sqlite3.Connection) -> None:
            epoch = connection.execute(
                "SELECT generation FROM tenant_plugin_execution_epochs "
                "WHERE tenant_id=? AND plugin_id=?", (tenant_id, plugin_id)
            ).fetchone()
            current = int(epoch["generation"]) if epoch is not None else 0
            grant = connection.execute(
                "SELECT 1 FROM tenant_plugin_grants "
                "WHERE tenant_id=? AND plugin_id=? AND permission=?",
                (tenant_id, plugin_id, permission),
            ).fetchone()
            if current != generation or grant is None:
                raise PermissionError("cannot register execution after authorization revocation")
            connection.execute(
                """INSERT INTO tenant_plugin_executions
                   (execution_id, tenant_id, plugin_id, pid, process_group,
                    start_ticks, uid, owner_pid, owner_start_ticks, owner_uid,
                    machine_id, boot_id, generation, started_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (execution_id, tenant_id, plugin_id, pid, process_group,
                 start_ticks, uid, owner_pid, owner_start_ticks, owner_uid,
                 machine_id, boot_id, generation, self._now()),
            )

        if db is not None:
            # The caller owns an active BEGIN IMMEDIATE launch transaction.
            insert(db)
        else:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                insert(connection)

    def list_host_executions(self, machine_id: str) -> list[dict[str, Any]]:
        if not isinstance(machine_id, str) or not machine_id.strip():
            raise ValueError("machine_id is required")
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM tenant_plugin_executions WHERE machine_id=? "
                "ORDER BY started_at", (machine_id,)
            ).fetchall()
        return [dict(row) for row in rows]

    def remove_execution(self, execution_id: str) -> bool:
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise ValueError("execution_id is required")
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM tenant_plugin_executions WHERE execution_id=?",
                (execution_id,),
            )
        return cursor.rowcount == 1

    def get_execution_generation(self, tenant_id: str, plugin_id: str) -> int:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
        ):
            raise ValueError("valid tenant and plugin identifiers are required")
        with self._connect() as db:
            row = db.execute(
                "SELECT generation FROM tenant_plugin_execution_epochs "
                "WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
        return int(row["generation"]) if row is not None else 0

    def delete(self, tenant_id: str, plugin_id: str, actor_id: str) -> bool:
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or not isinstance(actor_id, str) or not actor_id.strip()
            or not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id)
        ):
            raise ValueError("tenant, actor and plugin identifiers are required")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute(
                "SELECT 1 FROM tenant_plugins WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            ).fetchone()
            if exists is None:
                raise KeyError("Plugin not found")
            package_table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tenant_plugin_packages'"
            ).fetchone()
            if package_table is not None:
                packages = db.execute(
                    "SELECT COUNT(*) FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=?",
                    (tenant_id, plugin_id),
                ).fetchone()[0]
                if packages:
                    raise ValueError("uninstall all tenant plugin packages before deleting the declaration")
            # Preserve a monotonic authorization epoch across deletion and
            # re-registration. Otherwise an old process could become authorized
            # again if the same tenant/plugin ID and grant are recreated.
            db.execute(
                """INSERT INTO tenant_plugin_execution_epochs
                   (tenant_id, plugin_id, generation) VALUES (?, ?, 1)
                   ON CONFLICT(tenant_id, plugin_id)
                   DO UPDATE SET generation = generation + 1""",
                (tenant_id, plugin_id),
            )
            db.execute(
                "DELETE FROM tenant_plugins WHERE tenant_id=? AND plugin_id=?",
                (tenant_id, plugin_id),
            )
            self._audit(db, tenant_id, plugin_id, "deleted", None, actor_id)
        return True

    def list_audit(self, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute("SELECT event_id, plugin_id, action, permission, actor_id, occurred_at FROM tenant_plugin_audit WHERE tenant_id=? ORDER BY occurred_at DESC LIMIT ?", (tenant_id, limit)).fetchall()
        return [dict(row) for row in rows]
