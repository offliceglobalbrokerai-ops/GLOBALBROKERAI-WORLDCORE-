"""SQLite persistence for kernel module metadata and explicit grants."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX fallback
    msvcrt = None


_MAX_REPAIR_SNAPSHOT_BYTES = 16 * 1024 * 1024

_MAX_TENANT_CONFIG_VALUE_BYTES = 8 * 1024
_MAX_TENANT_CONFIG_ENTRIES = 256
_TENANT_CONFIG_TENANT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_TENANT_CONFIG_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_TENANT_CONFIG_FORBIDDEN = (
    "secret", "password", "token", "credential", "private", "api_key", "apikey",
)


def _validate_tenant_config_identity(tenant_id: str, key: str | None = None) -> None:
    if (
        not isinstance(tenant_id, str)
        or _TENANT_CONFIG_TENANT.fullmatch(tenant_id) is None
    ):
        raise ValueError("tenant_id must be a canonical ASCII identifier")
    if key is not None and (
        not isinstance(key, str)
        or len(key) > 100
        or _TENANT_CONFIG_KEY.fullmatch(key) is None
        or any(part in key for part in _TENANT_CONFIG_FORBIDDEN)
    ):
        raise ValueError("tenant configuration key is invalid or secret-like")



def _validate_timestamp(value: object, field: str) -> str:
    """Require an ISO-8601 timestamp with an explicit UTC offset."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty timezone-aware ISO-8601 timestamp")
    normalized = value.strip()
    candidate = normalized[:-1] + "+00:00" if normalized.endswith("Z") else normalized
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise ValueError(
            f"{field} must be a valid timezone-aware ISO-8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a UTC offset")
    return normalized


class KernelStore:
    """Persist kernel metadata only; no module code or executable payloads."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_recovery_lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def exclusive_recovery_lock(self) -> Iterator[None]:
        """Acquire a non-blocking process-wide startup lock for crash recovery."""
        if self.database_path == ":memory:":
            with self._memory_recovery_lock:
                yield
            return
        lock_path = Path(self.database_path).expanduser().with_name(
            Path(self.database_path).name + ".recovery.lock"
        )
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        locked = False
        try:
            if fcntl is not None:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise RuntimeError("another process owns the execution recovery lock") from exc
                locked = True
            elif msvcrt is not None:  # pragma: no cover - Windows
                os.lseek(descriptor, 0, os.SEEK_SET)
                try:
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    raise RuntimeError("another process owns the execution recovery lock") from exc
                locked = True
            else:  # pragma: no cover - unsupported platform
                raise RuntimeError("exclusive execution recovery locking is unsupported")
            yield
        finally:
            if locked:
                if fcntl is not None:
                    fcntl.flock(descriptor, fcntl.LOCK_UN)
                elif msvcrt is not None:  # pragma: no cover - Windows
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            os.close(descriptor)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            # Serialize schema inspection and migration across independent store instances.
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_modules (
                    module_id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('registered', 'enabled', 'disabled')),
                    dependencies TEXT NOT NULL DEFAULT '[]',
                    dependency_constraints TEXT NOT NULL DEFAULT '{}'
                )"""
            )
            module_columns = {
                row["name"] for row in connection.execute(
                    "PRAGMA table_info(kernel_modules)"
                ).fetchall()
            }
            if "dependency_constraints" not in module_columns:
                connection.execute(
                    "ALTER TABLE kernel_modules ADD COLUMN dependency_constraints TEXT NOT NULL DEFAULT '{}'"
                )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_grants (
                    module_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    PRIMARY KEY(module_id, capability)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_tenant_grants (
                    tenant_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    PRIMARY KEY(tenant_id, module_id, capability),
                    FOREIGN KEY(module_id) REFERENCES kernel_modules(module_id) ON DELETE CASCADE
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_events (
                    event_id TEXT PRIMARY KEY,
                    event_name TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_audit_log (
                    audit_seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_executions (
                    execution_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed','interrupted','cancelled')),
                    request_hash TEXT NOT NULL,
                    result TEXT,
                    error_code TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    owner_token TEXT,
                    heartbeat_at TEXT,
                    lease_expires_at TEXT
                )"""
            )
            execution_columns = {
                row["name"] for row in connection.execute(
                    "PRAGMA table_info(kernel_executions)"
                ).fetchall()
            }
            for column in ("started_at", "owner_token", "heartbeat_at", "lease_expires_at"):
                if column not in execution_columns:
                    connection.execute(
                        f"ALTER TABLE kernel_executions ADD COLUMN {column} TEXT"
                    )
            execution_schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='kernel_executions'"
            ).fetchone()
            if execution_schema is not None and "'cancelled'" not in str(execution_schema["sql"]):
                # SQLite cannot alter a CHECK constraint in place. Rebuild the table
                # transactionally and copy every existing execution record unchanged.
                connection.execute(
                    "ALTER TABLE kernel_executions RENAME TO kernel_executions_legacy"
                )
                connection.execute(
                    """CREATE TABLE kernel_executions (
                        execution_id TEXT PRIMARY KEY,
                        tenant_id TEXT NOT NULL,
                        module_id TEXT NOT NULL,
                        status TEXT NOT NULL CHECK(status IN (
                            'queued','running','succeeded','failed','interrupted','cancelled'
                        )),
                        request_hash TEXT NOT NULL,
                        result TEXT,
                        error_code TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        started_at TEXT,
                        owner_token TEXT,
                        heartbeat_at TEXT,
                        lease_expires_at TEXT
                    )"""
                )
                connection.execute(
                    """INSERT INTO kernel_executions
                       (execution_id,tenant_id,module_id,status,request_hash,result,error_code,
                        created_at,updated_at,started_at,owner_token,heartbeat_at,lease_expires_at)
                       SELECT execution_id,tenant_id,module_id,status,request_hash,result,
                              error_code,created_at,updated_at,started_at,owner_token,heartbeat_at,lease_expires_at
                       FROM kernel_executions_legacy"""
                )
                connection.execute("DROP TABLE kernel_executions_legacy")
            execution_columns = {
                row["name"] for row in connection.execute(
                    "PRAGMA table_info(kernel_executions)"
                ).fetchall()
            }
            if "priority" not in execution_columns:
                connection.execute(
                    "ALTER TABLE kernel_executions ADD COLUMN priority INTEGER NOT NULL DEFAULT 0"
                )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_execution_retries (
                    parent_execution_id TEXT PRIMARY KEY,
                    retry_execution_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(parent_execution_id) REFERENCES kernel_executions(execution_id),
                    FOREIGN KEY(retry_execution_id) REFERENCES kernel_executions(execution_id)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_execution_dependencies (
                    execution_id TEXT NOT NULL,
                    depends_on_execution_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(execution_id, depends_on_execution_id),
                    CHECK(execution_id <> depends_on_execution_id),
                    FOREIGN KEY(execution_id) REFERENCES kernel_executions(execution_id),
                    FOREIGN KEY(depends_on_execution_id) REFERENCES kernel_executions(execution_id)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_config (
                    config_key TEXT PRIMARY KEY,
                    config_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_tenant_config (
                    tenant_id TEXT NOT NULL,
                    config_key TEXT NOT NULL,
                    config_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(tenant_id, config_key)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_repair_plans (
                    plan_id TEXT PRIMARY KEY,
                    plan_payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_repair_snapshots (
                    plan_id TEXT PRIMARY KEY,
                    ciphertext BLOB NOT NULL,
                    ciphertext_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(plan_id) REFERENCES kernel_repair_plans(plan_id)
                        ON DELETE CASCADE
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_plugin_manifests (
                    plugin_id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    description TEXT NOT NULL,
                    permissions TEXT NOT NULL
                )"""
            )

    @staticmethod
    def _append_event_transaction(
        connection: sqlite3.Connection, event_id: str, event_name: str,
        payload: dict[str, object], occurred_at: str, actor_id: str = "system",
    ) -> bool:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        existing = connection.execute(
            """SELECT e.event_name,e.payload,a.actor_id FROM kernel_events e
               JOIN kernel_audit_log a ON a.event_id=e.event_id WHERE e.event_id=?""",
            (event_id,),
        ).fetchone()
        if existing is not None:
            if (existing["event_name"] != event_name or existing["payload"] != encoded
                    or existing["actor_id"] != actor_id):
                raise ValueError("event_id already exists with different audit content")
            return False
        connection.execute(
            """INSERT INTO kernel_events(event_id,event_name,payload,occurred_at)
               VALUES (?,?,?,?)""",
            (event_id, event_name, encoded, occurred_at),
        )
        previous = connection.execute(
            "SELECT entry_hash FROM kernel_audit_log ORDER BY audit_seq DESC LIMIT 1"
        ).fetchone()
        previous_hash = str(previous["entry_hash"]) if previous else "0" * 64
        audit_body = {
            "event_id": event_id, "actor_id": actor_id, "action": event_name,
            "payload": json.loads(encoded), "occurred_at": occurred_at,
            "previous_hash": previous_hash,
        }
        canonical = json.dumps(audit_body, sort_keys=True, separators=(",", ":"), default=str)
        entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        connection.execute(
            """INSERT INTO kernel_audit_log
               (event_id,actor_id,action,payload,occurred_at,previous_hash,entry_hash)
               VALUES (?,?,?,?,?,?,?)""",
            (event_id, actor_id, event_name, encoded, occurred_at, previous_hash, entry_hash),
        )
        return True

    def save_module_with_event(
        self, module_id: str, version: str, state: str, dependencies: tuple[str, ...],
        *, event_id: str, event_name: str, payload: dict[str, object], occurred_at: str,
        dependency_constraints: tuple[tuple[str, str], ...] = (),
    ) -> bool:
        encoded = json.dumps(dependencies, separators=(",", ":"))
        encoded_constraints = json.dumps(dict(dependency_constraints), sort_keys=True, separators=(",", ":"))
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT INTO kernel_modules
                   (module_id,version,state,dependencies,dependency_constraints)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(module_id) DO UPDATE SET
                   version=excluded.version,state=excluded.state,
                   dependencies=excluded.dependencies,
                   dependency_constraints=excluded.dependency_constraints""",
                (module_id, version, state, encoded, encoded_constraints),
            )
            return self._append_event_transaction(
                connection, event_id, event_name, payload, occurred_at
            )

    def delete_module_with_event(
        self, module_id: str, *, event_id: str, event_name: str,
        payload: dict[str, object], occurred_at: str,
    ) -> tuple[bool, bool]:
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM kernel_grants WHERE module_id=?", (module_id,))
            connection.execute("DELETE FROM kernel_tenant_grants WHERE module_id=?", (module_id,))
            cursor = connection.execute(
                "DELETE FROM kernel_modules WHERE module_id=?", (module_id,)
            )
            if cursor.rowcount != 1:
                return False, False
            inserted = self._append_event_transaction(
                connection, event_id, event_name, payload, occurred_at
            )
            return True, inserted

    def save_module(
        self, module_id: str, version: str, state: str, dependencies: tuple[str, ...],
        dependency_constraints: tuple[tuple[str, str], ...] = (),
    ) -> None:
        encoded = json.dumps(dependencies, separators=(",", ":"))
        encoded_constraints = json.dumps(dict(dependency_constraints), sort_keys=True, separators=(",", ":"))
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_modules
                   (module_id,version,state,dependencies,dependency_constraints)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(module_id) DO UPDATE SET
                   version=excluded.version,state=excluded.state,
                   dependencies=excluded.dependencies,
                   dependency_constraints=excluded.dependency_constraints""",
                (module_id, version, state, encoded, encoded_constraints),
            )

    def list_modules(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT module_id,version,state,dependencies,dependency_constraints
                   FROM kernel_modules ORDER BY module_id"""
            ).fetchall()
        return [
            {
                "module_id": row["module_id"],
                "version": row["version"],
                "state": row["state"],
                "dependencies": tuple(json.loads(row["dependencies"])),
                "dependency_constraints": tuple(sorted(
                    json.loads(row["dependency_constraints"] or "{}").items()
                )),
            }
            for row in rows
        ]

    def mutate_module_grant_with_event(
        self, module_id: str, capability: str, *, grant: bool,
        event_id: str, event_name: str, payload: dict[str, object],
        occurred_at: str, actor_id: str = "system",
    ) -> tuple[bool, bool]:
        """Atomically mutate a module grant and append its durable audit event."""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if grant:
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO kernel_grants(module_id,capability) VALUES (?,?)",
                    (module_id, capability),
                )
            else:
                cursor = connection.execute(
                    "DELETE FROM kernel_grants WHERE module_id=? AND capability=?",
                    (module_id, capability),
                )
            inserted = self._append_event_transaction(
                connection, event_id, event_name, payload, occurred_at, actor_id
            )
            return cursor.rowcount == 1, inserted

    def save_grant(self, module_id: str, capability: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO kernel_grants(module_id, capability) VALUES (?, ?)",
                (module_id, capability),
            )

    def delete_grant(self, module_id: str, capability: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM kernel_grants WHERE module_id = ? AND capability = ?",
                (module_id, capability),
            )
        return cursor.rowcount == 1

    def list_grants(self) -> list[tuple[str, str]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT module_id, capability FROM kernel_grants ORDER BY module_id, capability"
            ).fetchall()
        return [(row["module_id"], row["capability"]) for row in rows]

    def save_tenant_grant(self, tenant_id: str, module_id: str, capability: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO kernel_tenant_grants
                   (tenant_id, module_id, capability) VALUES (?, ?, ?)""",
                (tenant_id, module_id, capability),
            )

    def delete_tenant_grant(self, tenant_id: str, module_id: str, capability: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """DELETE FROM kernel_tenant_grants
                   WHERE tenant_id = ? AND module_id = ? AND capability = ?""",
                (tenant_id, module_id, capability),
            )
        return cursor.rowcount == 1

    def mutate_tenant_grant_with_event(
        self, tenant_id: str, module_id: str, capability: str, *, grant: bool,
        event_id: str, event_name: str, payload: dict[str, object],
        occurred_at: str, actor_id: str = "system",
    ) -> tuple[bool, bool]:
        """Atomically mutate a tenant grant and append its audit event."""
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if grant:
                cursor = connection.execute(
                    """INSERT OR IGNORE INTO kernel_tenant_grants
                       (tenant_id, module_id, capability) VALUES (?, ?, ?)""",
                    (tenant_id, module_id, capability),
                )
            else:
                cursor = connection.execute(
                    """DELETE FROM kernel_tenant_grants
                       WHERE tenant_id = ? AND module_id = ? AND capability = ?""",
                    (tenant_id, module_id, capability),
                )
            changed = cursor.rowcount == 1
            if not changed:
                return False, False

            inserted = self._append_event_transaction(
                connection, event_id, event_name, payload, occurred_at, actor_id
            )
            return True, inserted

    def has_tenant_grant(self, tenant_id: str, module_id: str, capability: str) -> bool:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT 1 FROM kernel_tenant_grants
                   WHERE tenant_id = ? AND module_id = ? AND capability = ?""",
                (tenant_id, module_id, capability),
            ).fetchone()
        return row is not None

    def list_tenant_grants(self, tenant_id: str | None = None) -> list[tuple[str, str, str]]:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                rows = connection.execute(
                    """SELECT tenant_id, module_id, capability FROM kernel_tenant_grants
                       ORDER BY tenant_id, module_id, capability"""
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT tenant_id, module_id, capability FROM kernel_tenant_grants
                       WHERE tenant_id = ? ORDER BY module_id, capability""",
                    (tenant_id,),
                ).fetchall()
        return [(row["tenant_id"], row["module_id"], row["capability"]) for row in rows]

    def delete_module(self, module_id: str) -> bool:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM kernel_grants WHERE module_id = ?", (module_id,))
            connection.execute("DELETE FROM kernel_tenant_grants WHERE module_id = ?", (module_id,))
            cursor = connection.execute(
                "DELETE FROM kernel_modules WHERE module_id = ?", (module_id,)
            )
        return cursor.rowcount == 1

    def append_event(
        self, event_id: str, event_name: str, payload: dict[str, object], occurred_at: str,
        actor_id: str = "system",
    ) -> bool:
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return self._append_event_transaction(
                connection, event_id, event_name, payload, occurred_at, actor_id
            )

    def list_audit(self, limit: int = 100) -> list[dict[str, object]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT audit_seq, event_id, actor_id, action, payload, occurred_at,
                          previous_hash, entry_hash
                   FROM kernel_audit_log ORDER BY audit_seq DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "sequence": row["audit_seq"], "event_id": row["event_id"],
                "actor_id": row["actor_id"], "action": row["action"],
                "payload": json.loads(row["payload"]), "occurred_at": row["occurred_at"],
                "previous_hash": row["previous_hash"], "entry_hash": row["entry_hash"],
            }
            for row in rows
        ]

    @staticmethod
    def _audit_integrity_connection(connection: sqlite3.Connection) -> dict[str, object]:
        rows = connection.execute(
            """SELECT audit_seq, event_id, actor_id, action, payload, occurred_at,
                      previous_hash, entry_hash
               FROM kernel_audit_log ORDER BY audit_seq ASC"""
        ).fetchall()
        events = connection.execute(
            """SELECT event_id, event_name, payload, occurred_at
               FROM kernel_events"""
        ).fetchall()
        expected_previous = "0" * 64
        audited_ids: set[str] = set()
        for row in rows:
            body = {
                "event_id": row["event_id"], "actor_id": row["actor_id"],
                "action": row["action"], "payload": json.loads(row["payload"]),
                "occurred_at": row["occurred_at"], "previous_hash": row["previous_hash"],
            }
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
            calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if row["previous_hash"] != expected_previous or row["entry_hash"] != calculated:
                return {"ok": False, "entries": len(rows), "invalid_sequence": row["audit_seq"]}
            audited_ids.add(row["event_id"])
            expected_previous = row["entry_hash"]
        event_by_id = {row["event_id"]: row for row in events}
        for row in rows:
            event = event_by_id.get(row["event_id"])
            if event is None or (
                event["event_name"] != row["action"]
                or event["payload"] != row["payload"]
                or event["occurred_at"] != row["occurred_at"]
            ):
                return {"ok": False, "entries": len(rows), "invalid_sequence": row["audit_seq"]}
        if any(event_id not in audited_ids for event_id in event_by_id):
            return {"ok": False, "entries": len(rows), "invalid_sequence": -1}
        return {"ok": True, "entries": len(rows), "invalid_sequence": None}

    def audit_integrity(self) -> dict[str, object]:
        with self._lock:
            connection = self._connect()
            try:
                return self._audit_integrity_connection(connection)
            finally:
                connection.close()

    def list_events(self, limit: int = 100) -> list[dict[str, object]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT event_id, event_name, payload, occurred_at
                   FROM kernel_events ORDER BY occurred_at DESC, event_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "name": row["event_name"],
                "payload": json.loads(row["payload"]),
                "occurred_at": row["occurred_at"],
            }
            for row in rows
        ]


    def create_execution(
        self, execution_id: str, tenant_id: str, module_id: str,
        request_hash: str, created_at: str, *,
        event_id: str | None = None, event_name: str | None = None,
        event_payload: dict[str, object] | None = None, actor_id: str = "system",
    ) -> bool:
        """Create an idempotent execution record and optional audit event atomically."""
        _validate_timestamp(created_at, "created_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT tenant_id,module_id,request_hash FROM kernel_executions WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            if row is not None:
                if (row["tenant_id"], row["module_id"], row["request_hash"]) != (
                    tenant_id, module_id, request_hash
                ):
                    raise ValueError("execution_id already exists with different request content")
                return False
            if event_id is not None or event_name is not None or event_payload is not None:
                if (not isinstance(event_id, str) or not event_id.strip()
                        or not isinstance(event_name, str) or not event_name.strip()
                        or not isinstance(event_payload, dict)
                        or not isinstance(actor_id, str) or not actor_id.strip()):
                    raise ValueError("execution creation event requires ID, name, payload and actor")
            connection.execute(
                """INSERT INTO kernel_executions
                   (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
                   VALUES (?,?,?,'queued',?,?,?)""",
                (execution_id, tenant_id, module_id, request_hash, created_at, created_at),
            )
            if event_id is not None:
                self._append_event_transaction(
                    connection, event_id, str(event_name), event_payload or {},
                    created_at, actor_id,
                )
            return True

    def create_retry_execution(
        self, parent_execution_id: str, retry_execution_id: str, created_at: str,
    ) -> bool:
        """Explicitly queue one same-request retry for a failed/interrupted execution."""
        if not isinstance(parent_execution_id, str) or not parent_execution_id.strip():
            raise ValueError("parent_execution_id must be a non-empty string")
        if not isinstance(retry_execution_id, str) or not retry_execution_id.strip():
            raise ValueError("retry_execution_id must be a non-empty string")
        if parent_execution_id == retry_execution_id:
            raise ValueError("retry_execution_id must differ from parent_execution_id")
        _validate_timestamp(created_at, "created_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            parent = connection.execute(
                """SELECT tenant_id,module_id,request_hash,status
                   FROM kernel_executions WHERE execution_id=?""",
                (parent_execution_id,),
            ).fetchone()
            if parent is None:
                raise ValueError("parent execution does not exist")
            if parent["status"] not in {"failed", "interrupted"}:
                raise ValueError("only failed or interrupted executions may be retried")
            existing_retry = connection.execute(
                "SELECT retry_execution_id FROM kernel_execution_retries WHERE parent_execution_id=?",
                (parent_execution_id,),
            ).fetchone()
            if existing_retry is not None:
                if existing_retry["retry_execution_id"] == retry_execution_id:
                    return False
                raise ValueError("parent execution already has an explicit retry")
            existing_id = connection.execute(
                "SELECT tenant_id,module_id,request_hash FROM kernel_executions WHERE execution_id=?",
                (retry_execution_id,),
            ).fetchone()
            expected = (parent["tenant_id"], parent["module_id"], parent["request_hash"])
            if existing_id is not None:
                if (existing_id["tenant_id"], existing_id["module_id"], existing_id["request_hash"]) != expected:
                    raise ValueError("retry execution ID already exists with different request content")
                raise ValueError("retry execution ID already exists without this retry relationship")
            connection.execute(
                """INSERT INTO kernel_executions
                   (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
                   VALUES (?,?,?,'queued',?,?,?)""",
                (retry_execution_id, parent["tenant_id"], parent["module_id"],
                 parent["request_hash"], created_at, created_at),
            )
            connection.execute(
                """INSERT INTO kernel_execution_retries
                   (parent_execution_id,retry_execution_id,created_at) VALUES (?,?,?)""",
                (parent_execution_id, retry_execution_id, created_at),
            )
            return True

    def add_execution_dependency(
        self, execution_id: str, depends_on_execution_id: str, created_at: str,
    ) -> bool:
        """Add a same-tenant dependency while preventing cycles and late mutation."""
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise ValueError("execution_id must be a non-empty string")
        if not isinstance(depends_on_execution_id, str) or not depends_on_execution_id.strip():
            raise ValueError("depends_on_execution_id must be a non-empty string")
        if execution_id == depends_on_execution_id:
            raise ValueError("an execution cannot depend on itself")
        _validate_timestamp(created_at, "created_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            dependent = connection.execute(
                "SELECT tenant_id,status FROM kernel_executions WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            prerequisite = connection.execute(
                "SELECT tenant_id FROM kernel_executions WHERE execution_id=?",
                (depends_on_execution_id,),
            ).fetchone()
            if dependent is None or prerequisite is None:
                raise ValueError("both executions must exist before adding a dependency")
            if dependent["tenant_id"] != prerequisite["tenant_id"]:
                raise ValueError("execution dependencies cannot cross tenant boundaries")
            if dependent["status"] != "queued":
                raise ValueError("dependencies can only be changed while execution is queued")
            cycle = connection.execute(
                """WITH RECURSIVE ancestors(node) AS (
                       SELECT depends_on_execution_id FROM kernel_execution_dependencies
                       WHERE execution_id=?
                       UNION
                       SELECT d.depends_on_execution_id
                       FROM kernel_execution_dependencies d
                       JOIN ancestors a ON d.execution_id=a.node
                   ) SELECT 1 FROM ancestors WHERE node=? LIMIT 1""",
                (depends_on_execution_id, execution_id),
            ).fetchone()
            if cycle is not None:
                raise ValueError("execution dependency would create a cycle")
            cursor = connection.execute(
                """INSERT OR IGNORE INTO kernel_execution_dependencies
                   (execution_id,depends_on_execution_id,created_at) VALUES (?,?,?)""",
                (execution_id, depends_on_execution_id, created_at),
            )
            return cursor.rowcount == 1

    def list_execution_dependencies(self, execution_id: str) -> list[dict[str, str]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT d.depends_on_execution_id,e.status,e.tenant_id
                   FROM kernel_execution_dependencies d
                   JOIN kernel_executions e ON e.execution_id=d.depends_on_execution_id
                   WHERE d.execution_id=? ORDER BY d.depends_on_execution_id""",
                (execution_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def set_execution_priority(self, execution_id: str, priority: int) -> bool:
        """Set queued work priority; higher integers dispatch first."""
        if isinstance(priority, bool) or not isinstance(priority, int) or not -100 <= priority <= 100:
            raise ValueError("priority must be an integer between -100 and 100")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT status,priority FROM kernel_executions WHERE execution_id=?",
                (execution_id,),
            ).fetchone()
            if row is None:
                raise ValueError("execution does not exist")
            if row["status"] != "queued":
                raise ValueError("priority can only be changed while execution is queued")
            if row["priority"] == priority:
                return False
            connection.execute(
                "UPDATE kernel_executions SET priority=? WHERE execution_id=? AND status='queued'",
                (priority, execution_id),
            )
            return True

    def list_ready_executions(
        self, limit: int = 100, *, as_of: str | None = None,
        aging_interval_seconds: int = 300,
    ) -> list[dict[str, object]]:
        """List ready work using priority aging to prevent indefinite starvation.

        Each complete aging interval raises effective priority by one point,
        capped at 100. The stored priority is never modified by this read.
        """
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer between 1 and 500")
        if (isinstance(aging_interval_seconds, bool)
                or not isinstance(aging_interval_seconds, int)
                or aging_interval_seconds <= 0):
            raise ValueError("aging_interval_seconds must be a positive integer")
        if as_of is None:
            as_of = datetime.now().astimezone().isoformat()
        _validate_timestamp(as_of, "as_of")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT e.execution_id,e.tenant_id,e.module_id,e.request_hash,
                          e.created_at,e.updated_at,e.priority,
                          MIN(100, e.priority + MAX(0, CAST(
                              (julianday(?) - julianday(e.created_at)) * 86400 / ?
                              AS INTEGER))) AS effective_priority
                   FROM kernel_executions e
                   WHERE e.status='queued'
                     AND NOT EXISTS (
                       SELECT 1 FROM kernel_execution_dependencies d
                       JOIN kernel_executions p ON p.execution_id=d.depends_on_execution_id
                       WHERE d.execution_id=e.execution_id AND p.status <> 'succeeded'
                     )
                   ORDER BY effective_priority DESC,e.created_at,e.execution_id LIMIT ?""",
                (as_of, aging_interval_seconds, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def transition_execution(
        self, execution_id: str, expected_status: str, status: str, updated_at: str,
        *, result: dict[str, object] | None = None, error_code: str | None = None,
        event_id: str | None = None, event_name: str | None = None,
        event_payload: dict[str, object] | None = None, actor_id: str = "system",
    ) -> bool:
        _validate_timestamp(updated_at, "updated_at")
        allowed_transitions = {
            "queued": {"running", "interrupted", "cancelled"},
            "running": {"succeeded", "failed", "interrupted", "cancelled"},
        }
        if status not in {"queued", "running", "succeeded", "failed", "interrupted", "cancelled"}:
            raise ValueError("invalid execution status")
        if status not in allowed_transitions.get(expected_status, set()):
            raise ValueError("invalid execution state transition")
        if result is not None and not isinstance(result, dict):
            raise ValueError("execution result must be a JSON object")
        if error_code is not None and (
            not isinstance(error_code, str) or not error_code.strip() or len(error_code) > 128
        ):
            raise ValueError("error_code must be a non-empty string of at most 128 characters")
        if status == "succeeded" and (result is None or error_code is not None):
            raise ValueError("succeeded executions require a result and cannot have an error_code")
        if status in {"failed", "interrupted", "cancelled"} and (
            result is not None or error_code is None
        ):
            raise ValueError("unsuccessful terminal executions require an error_code and no result")
        if status in {"queued", "running"} and (result is not None or error_code is not None):
            raise ValueError("non-terminal executions cannot contain a result or error_code")
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) if result is not None else None
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if event_id is not None or event_name is not None or event_payload is not None:
                if (not isinstance(event_id, str) or not event_id.strip()
                        or not isinstance(event_name, str) or not event_name.strip()
                        or not isinstance(event_payload, dict)
                        or not isinstance(actor_id, str) or not actor_id.strip()):
                    raise ValueError("execution transition event requires an ID, name, payload and actor")
            cursor = connection.execute(
                """UPDATE kernel_executions
                   SET status=?,result=?,error_code=?,updated_at=?,
                       started_at=CASE
                         WHEN ?='running' AND ?='queued'
                         THEN COALESCE(started_at,?) ELSE started_at END
                   WHERE execution_id=? AND status=?""",
                (status, encoded, error_code, updated_at, status, expected_status,
                 updated_at, execution_id, expected_status),
            )
            if cursor.rowcount != 1:
                return False
            if event_id is not None:
                self._append_event_transaction(
                    connection, event_id, str(event_name), event_payload or {},
                    updated_at, actor_id,
                )
            return True

    def transition_execution_owned(
        self, execution_id: str, owner_token: str, expected_status: str, status: str,
        updated_at: str, *, result: dict[str, object] | None = None,
        error_code: str | None = None, event_id: str | None = None,
        event_name: str | None = None, event_payload: dict[str, object] | None = None,
        actor_id: str = "system",
    ) -> bool:
        """Apply an owned state transition and its audit event in one transaction."""
        if not isinstance(owner_token, str) or not owner_token.strip() or len(owner_token) > 256:
            raise ValueError("owner_token must be a non-empty string of at most 256 characters")
        _validate_timestamp(updated_at, "updated_at")
        if expected_status != "running" or status not in {"succeeded", "failed", "cancelled", "interrupted"}:
            raise ValueError("owned transitions must move running work to a terminal state")
        if result is not None and not isinstance(result, dict):
            raise ValueError("execution result must be a JSON object")
        if error_code is not None and (
            not isinstance(error_code, str) or not error_code.strip() or len(error_code) > 128
        ):
            raise ValueError("error_code must be a non-empty string of at most 128 characters")
        if status == "succeeded" and (result is None or error_code is not None):
            raise ValueError("succeeded executions require a result and cannot have an error_code")
        if status != "succeeded" and (result is not None or error_code is None):
            raise ValueError("unsuccessful terminal executions require an error_code and no result")
        if event_id is not None or event_name is not None or event_payload is not None:
            if (not isinstance(event_id, str) or not event_id.strip()
                    or not isinstance(event_name, str) or not event_name.strip()
                    or not isinstance(event_payload, dict)):
                raise ValueError("execution audit event requires an ID, name and object payload")
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False) if result is not None else None
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE kernel_executions
                   SET status=?, result=?, error_code=?, updated_at=?,
                       owner_token=NULL, lease_expires_at=NULL
                   WHERE execution_id=? AND status='running' AND owner_token=?
                     AND lease_expires_at IS NOT NULL
                     AND julianday(lease_expires_at) > julianday(?)""",
                (status, encoded, error_code, updated_at, execution_id, owner_token, updated_at),
            )
            if cursor.rowcount != 1:
                return False
            if event_id is not None:
                self._append_event_transaction(
                    connection, event_id, str(event_name), event_payload or {},
                    updated_at, actor_id,
                )
            return True

    def claim_execution(
        self, execution_id: str, owner_token: str, heartbeat_at: str, lease_expires_at: str,
        *, event_id: str | None = None, event_name: str | None = None,
        event_payload: dict[str, object] | None = None, actor_id: str = "system",
    ) -> bool:
        """Atomically claim queued work and append its optional audit event."""
        if not isinstance(owner_token, str) or not owner_token.strip() or len(owner_token) > 256:
            raise ValueError("owner_token must be a non-empty string of at most 256 characters")
        _validate_timestamp(heartbeat_at, "heartbeat_at")
        _validate_timestamp(lease_expires_at, "lease_expires_at")
        heartbeat = datetime.fromisoformat(heartbeat_at.strip().replace("Z", "+00:00"))
        expires = datetime.fromisoformat(lease_expires_at.strip().replace("Z", "+00:00"))
        if expires <= heartbeat:
            raise ValueError("lease_expires_at must be later than heartbeat_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if event_id is not None or event_name is not None or event_payload is not None:
                if (not isinstance(event_id, str) or not event_id.strip()
                        or not isinstance(event_name, str) or not event_name.strip()
                        or not isinstance(event_payload, dict)
                        or not isinstance(actor_id, str) or not actor_id.strip()):
                    raise ValueError("execution claim event requires ID, name, payload and actor")
            cursor = connection.execute(
                """UPDATE kernel_executions
                   SET status='running', owner_token=?, heartbeat_at=?,
                       lease_expires_at=?, updated_at=?, started_at=COALESCE(started_at,?)
                   WHERE execution_id=? AND status='queued' AND owner_token IS NULL""",
                (owner_token, heartbeat_at, lease_expires_at, heartbeat_at, heartbeat_at, execution_id),
            )
            if cursor.rowcount != 1:
                return False
            if event_id is not None:
                self._append_event_transaction(
                    connection, event_id, str(event_name), event_payload or {},
                    heartbeat_at, actor_id,
                )
            return True

    def heartbeat_execution(
        self, execution_id: str, owner_token: str, heartbeat_at: str, lease_expires_at: str,
    ) -> bool:
        """Renew a lease only for its current owner and before its current expiry."""
        if not isinstance(owner_token, str) or not owner_token.strip() or len(owner_token) > 256:
            raise ValueError("owner_token must be a non-empty string of at most 256 characters")
        _validate_timestamp(heartbeat_at, "heartbeat_at")
        _validate_timestamp(lease_expires_at, "lease_expires_at")
        heartbeat = datetime.fromisoformat(heartbeat_at.strip().replace("Z", "+00:00"))
        expires = datetime.fromisoformat(lease_expires_at.strip().replace("Z", "+00:00"))
        if expires <= heartbeat:
            raise ValueError("lease_expires_at must be later than heartbeat_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE kernel_executions
                   SET heartbeat_at=?, lease_expires_at=?, updated_at=?
                   WHERE execution_id=? AND status='running' AND owner_token=?
                     AND lease_expires_at IS NOT NULL
                     AND julianday(lease_expires_at) > julianday(?)
                     AND julianday(heartbeat_at) < julianday(?)
                     AND julianday(lease_expires_at) < julianday(?)""",
                (heartbeat_at, lease_expires_at, heartbeat_at, execution_id,
                 owner_token, heartbeat_at, heartbeat_at, lease_expires_at),
            )
            return cursor.rowcount == 1

    def list_executions(self, statuses: tuple[str, ...] | None = None) -> list[dict[str, object]]:
        with self._lock, self._connect() as connection:
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                rows = connection.execute(
                    f"SELECT * FROM kernel_executions WHERE status IN ({placeholders}) ORDER BY created_at,execution_id",
                    statuses,
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM kernel_executions ORDER BY created_at,execution_id"
                ).fetchall()
        return [{
            "execution_id": row["execution_id"], "tenant_id": row["tenant_id"],
            "module_id": row["module_id"], "status": row["status"],
            "request_hash": row["request_hash"],
            "result": json.loads(row["result"]) if row["result"] else None,
            "error_code": row["error_code"], "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "started_at": row["started_at"],
            "owner_token": row["owner_token"],
            "heartbeat_at": row["heartbeat_at"],
            "lease_expires_at": row["lease_expires_at"],
        } for row in rows]

    def execution_timing_metrics(self) -> dict[str, float | int | None]:
        """Return aggregate queue-wait and execution durations without tenant data."""
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT
                     COUNT(CASE WHEN started_at IS NOT NULL THEN 1 END) AS started_samples,
                     AVG(CASE WHEN started_at IS NOT NULL
                         THEN MAX(0, (julianday(started_at)-julianday(created_at))*86400)
                         END) AS average_queue_wait_seconds,
                     COUNT(CASE WHEN started_at IS NOT NULL
                         AND status IN ('succeeded','failed','cancelled','interrupted')
                         THEN 1 END) AS completed_samples,
                     AVG(CASE WHEN started_at IS NOT NULL
                         AND status IN ('succeeded','failed','cancelled','interrupted')
                         THEN MAX(0, (julianday(updated_at)-julianday(started_at))*86400)
                         END) AS average_execution_seconds
                   FROM kernel_executions"""
            ).fetchone()
        return {
            "queue_wait_samples": int(row["started_samples"] or 0),
            "average_queue_wait_seconds": (
                float(row["average_queue_wait_seconds"])
                if row["average_queue_wait_seconds"] is not None else None
            ),
            "execution_samples": int(row["completed_samples"] or 0),
            "average_execution_seconds": (
                float(row["average_execution_seconds"])
                if row["average_execution_seconds"] is not None else None
            ),
        }

    def execution_status_counts(self) -> dict[str, int]:
        """Return aggregate execution counts without tenant IDs or request data."""
        counts = {
            "queued": 0, "running": 0, "succeeded": 0,
            "failed": 0, "cancelled": 0, "interrupted": 0,
        }
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT status,COUNT(*) AS total FROM kernel_executions GROUP BY status"
            ).fetchall()
        for row in rows:
            status = str(row["status"])
            if status in counts:
                counts[status] = int(row["total"])
        return counts

    def get_execution(self, execution_id: str) -> dict[str, object] | None:
        """Fetch one execution by its primary key."""
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM kernel_executions WHERE execution_id = ?",
                (execution_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "execution_id": row["execution_id"], "tenant_id": row["tenant_id"],
            "module_id": row["module_id"], "status": row["status"],
            "request_hash": row["request_hash"],
            "result": json.loads(row["result"]) if row["result"] else None,
            "error_code": row["error_code"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "started_at": row["started_at"],
            "owner_token": row["owner_token"],
            "heartbeat_at": row["heartbeat_at"], "lease_expires_at": row["lease_expires_at"],
        }

    def list_recoverable_executions(
        self, as_of: str, *, older_than: str,
    ) -> list[dict[str, object]]:
        """Preview stale executions without changing state or ownership."""
        _validate_timestamp(as_of, "as_of")
        _validate_timestamp(older_than, "older_than")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT execution_id,tenant_id,module_id,status,request_hash,
                          created_at,updated_at,owner_token,heartbeat_at,lease_expires_at,
                          CASE WHEN lease_expires_at IS NOT NULL THEN 'expired_lease'
                               ELSE 'legacy_stale_timestamp' END AS recovery_reason
                   FROM kernel_executions
                   WHERE status IN ('queued','running')
                     AND (
                       (lease_expires_at IS NOT NULL
                        AND julianday(lease_expires_at) IS NOT NULL
                        AND julianday(lease_expires_at) < julianday(?))
                       OR
                       (lease_expires_at IS NULL
                        AND julianday(updated_at) IS NOT NULL
                        AND julianday(updated_at) < julianday(?))
                     )
                   ORDER BY created_at,execution_id""",
                (as_of, older_than),
            ).fetchall()
        return [dict(row) for row in rows]

    def recover_interrupted_executions(
        self, updated_at: str, *, older_than: str | None = None
    ) -> int:
        """Mark stale work interrupted with one durable audit event per execution."""
        _validate_timestamp(updated_at, "updated_at")
        if older_than is None:
            older_than = updated_at
        _validate_timestamp(older_than, "older_than")
        stale_predicate = """status IN ('queued','running')
            AND (
              (lease_expires_at IS NOT NULL
               AND julianday(lease_expires_at) IS NOT NULL
               AND julianday(lease_expires_at) < julianday(?))
              OR
              (lease_expires_at IS NULL
               AND julianday(updated_at) IS NOT NULL
               AND julianday(updated_at) < julianday(?))
            )"""
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            stale = connection.execute(
                f"""SELECT execution_id,tenant_id,module_id,status
                    FROM kernel_executions WHERE {stale_predicate}
                    ORDER BY execution_id""",
                (updated_at, older_than),
            ).fetchall()
            recovered = 0
            for row in stale:
                execution_id = str(row["execution_id"])
                event_id = f"execution:{execution_id}:interrupted"
                cursor = connection.execute(
                    f"""UPDATE kernel_executions
                        SET status='interrupted',error_code='process_restart',
                            updated_at=?,owner_token=NULL,lease_expires_at=NULL
                        WHERE execution_id=? AND {stale_predicate}""",
                    (updated_at, execution_id, updated_at, older_than),
                )
                if cursor.rowcount != 1:
                    continue
                self._append_event_transaction(
                    connection, event_id, "kernel.execution.interrupted",
                    {
                        "execution_id": execution_id,
                        "tenant_id": str(row["tenant_id"]),
                        "module_id": str(row["module_id"]),
                        "previous_status": str(row["status"]),
                        "error_code": "process_restart",
                    },
                    updated_at, "kernel-recovery",
                )
                recovered += 1
            return recovered


    def save_repair_plan(
        self, plan_id: str, plan: dict[str, object], updated_at: str,
    ) -> None:
        """Persist a JSON-safe repair plan; recovery snapshots are never stored here."""
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise ValueError("plan_id must be a non-empty string")
        if not isinstance(plan, dict) or plan.get("plan_id") != plan_id:
            raise ValueError("repair plan identity does not match its key")
        encoded = json.dumps(
            plan, sort_keys=True, separators=(",", ":"), allow_nan=False,
        )
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_repair_plans(plan_id, plan_payload, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(plan_id) DO UPDATE SET
                   plan_payload=excluded.plan_payload,
                   updated_at=excluded.updated_at""",
                (plan_id, encoded, updated_at),
            )

    def list_repair_plans(self) -> list[dict[str, object]]:
        """Load persisted plan metadata in stable update order."""
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT plan_payload FROM kernel_repair_plans
                   ORDER BY updated_at, plan_id"""
            ).fetchall()
        plans = []
        for row in rows:
            payload = json.loads(row["plan_payload"])
            if isinstance(payload, dict):
                plans.append(payload)
        return plans


    def save_repair_snapshot(
        self, plan_id: str, ciphertext: bytes, created_at: str,
    ) -> str:
        """Persist opaque authenticated-encryption output; plaintext is never accepted."""
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise ValueError("plan_id must be a non-empty string")
        if not isinstance(ciphertext, bytes) or not ciphertext:
            raise ValueError("encrypted snapshot must be non-empty bytes")
        if len(ciphertext) > _MAX_REPAIR_SNAPSHOT_BYTES:
            raise ValueError("encrypted snapshot exceeds the 16 MiB storage limit")
        digest = hashlib.sha256(ciphertext).hexdigest()
        with self._lock, self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM kernel_repair_plans WHERE plan_id = ?", (plan_id,)
            ).fetchone()
            if exists is None:
                raise KeyError("repair plan not found")
            connection.execute(
                """INSERT INTO kernel_repair_snapshots
                   (plan_id, ciphertext, ciphertext_sha256, created_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(plan_id) DO UPDATE SET
                   ciphertext=excluded.ciphertext,
                   ciphertext_sha256=excluded.ciphertext_sha256,
                   created_at=excluded.created_at""",
                (plan_id, sqlite3.Binary(ciphertext), digest, created_at),
            )
        return digest

    def get_repair_snapshot(self, plan_id: str) -> dict[str, object] | None:
        """Return encrypted bytes only after checking their at-rest digest."""
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT ciphertext, ciphertext_sha256, created_at
                   FROM kernel_repair_snapshots WHERE plan_id = ?""",
                (plan_id,),
            ).fetchone()
        if row is None:
            return None
        ciphertext = bytes(row["ciphertext"])
        digest = hashlib.sha256(ciphertext).hexdigest()
        if digest != row["ciphertext_sha256"]:
            raise ValueError("encrypted repair snapshot integrity check failed")
        return {
            "ciphertext": ciphertext,
            "ciphertext_sha256": digest,
            "created_at": str(row["created_at"]),
        }

    def delete_repair_snapshot(self, plan_id: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM kernel_repair_snapshots WHERE plan_id = ?", (plan_id,)
            )
        return cursor.rowcount == 1


    def save_tenant_config_with_event(
        self, tenant_id: str, key: str, value: object, updated_at: str,
        *, event_id: str, event_name: str, payload: dict[str, object],
        actor_id: str = "system",
    ) -> bool:
        """Atomically persist one tenant setting and its non-secret audit event."""
        _validate_tenant_config_identity(tenant_id, key)
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        )
        if len(encoded.encode("utf-8")) > _MAX_TENANT_CONFIG_VALUE_BYTES:
            raise ValueError("tenant configuration value exceeds 8 KiB")
        _validate_timestamp(updated_at, "updated_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT 1 FROM kernel_tenant_config WHERE tenant_id=? AND config_key=?",
                (tenant_id, key),
            ).fetchone()
            if existing is None:
                count = connection.execute(
                    "SELECT COUNT(*) AS count FROM kernel_tenant_config WHERE tenant_id=?",
                    (tenant_id,),
                ).fetchone()["count"]
                if count >= _MAX_TENANT_CONFIG_ENTRIES:
                    raise ValueError("tenant configuration entry limit reached")
            connection.execute(
                """INSERT INTO kernel_tenant_config
                   (tenant_id,config_key,config_value,updated_at) VALUES (?,?,?,?)
                   ON CONFLICT(tenant_id,config_key) DO UPDATE SET
                   config_value=excluded.config_value,updated_at=excluded.updated_at""",
                (tenant_id, key, encoded, updated_at),
            )
            return self._append_event_transaction(
                connection, event_id, event_name, payload, updated_at, actor_id,
            )

    def get_tenant_config(self, tenant_id: str, key: str) -> dict[str, object] | None:
        _validate_tenant_config_identity(tenant_id, key)
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT tenant_id,config_key,config_value,updated_at
                   FROM kernel_tenant_config WHERE tenant_id=? AND config_key=?""",
                (tenant_id, key),
            ).fetchone()
        if row is None:
            return None
        return {
            "tenant_id": row["tenant_id"], "key": row["config_key"],
            "value": json.loads(row["config_value"]), "updated_at": row["updated_at"],
        }

    def list_tenant_config(self, tenant_id: str) -> list[dict[str, object]]:
        _validate_tenant_config_identity(tenant_id)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT tenant_id,config_key,config_value,updated_at
                   FROM kernel_tenant_config WHERE tenant_id=? ORDER BY config_key""",
                (tenant_id,),
            ).fetchall()
        return [
            {
                "tenant_id": row["tenant_id"], "key": row["config_key"],
                "value": json.loads(row["config_value"]), "updated_at": row["updated_at"],
            }
            for row in rows
        ]

    def delete_tenant_config_with_event(
        self, tenant_id: str, key: str, updated_at: str,
        *, event_id: str, event_name: str, payload: dict[str, object],
        actor_id: str = "system",
    ) -> tuple[bool, bool]:
        """Atomically delete one tenant setting and append its audit event."""
        _validate_tenant_config_identity(tenant_id, key)
        _validate_timestamp(updated_at, "updated_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                "DELETE FROM kernel_tenant_config WHERE tenant_id=? AND config_key=?",
                (tenant_id, key),
            )
            if cursor.rowcount != 1:
                return False, False
            inserted = self._append_event_transaction(
                connection, event_id, event_name, payload, updated_at, actor_id,
            )
            return True, inserted

    def save_config(self, key: str, value: object, updated_at: str) -> None:
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_config(config_key, config_value, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(config_key) DO UPDATE SET
                   config_value=excluded.config_value, updated_at=excluded.updated_at""",
                (key, encoded, updated_at),
            )

    def get_config(self, key: str) -> dict[str, object] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT config_key, config_value, updated_at FROM kernel_config WHERE config_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        return {"key": row["config_key"], "value": json.loads(row["config_value"]), "updated_at": row["updated_at"]}

    def list_config(self) -> list[dict[str, object]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT config_key, config_value, updated_at FROM kernel_config ORDER BY config_key"
            ).fetchall()
        return [
            {"key": row["config_key"], "value": json.loads(row["config_value"]), "updated_at": row["updated_at"]}
            for row in rows
        ]

    def delete_config(self, key: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute("DELETE FROM kernel_config WHERE config_key = ?", (key,))
        return cursor.rowcount == 1

    def backup_to(self, destination: str | Path) -> dict[str, object]:
        """Create a new consistent SQLite backup and verify its integrity and audit chain."""
        if self.database_path == ":memory:":
            raise ValueError("online backup requires a persistent file-backed kernel database")
        target = Path(destination).expanduser().resolve(strict=False)
        source_path = Path(self.database_path).expanduser().resolve(strict=True)
        if target == source_path:
            raise ValueError("backup destination must differ from the live database")
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)
        source = None
        backup = None
        try:
            with self._lock:
                source = self._connect()
                backup = sqlite3.connect(str(target), timeout=10)
                backup.row_factory = sqlite3.Row
                backup.execute("PRAGMA busy_timeout = 10000")
                source.backup(backup)
                integrity = str(backup.execute("PRAGMA integrity_check").fetchone()[0])
                foreign_key_errors = backup.execute("PRAGMA foreign_key_check").fetchall()
                audit = self._audit_integrity_connection(backup)
                counts = {
                    "modules": int(backup.execute("SELECT COUNT(*) FROM kernel_modules").fetchone()[0]),
                    "grants": int(backup.execute("SELECT COUNT(*) FROM kernel_grants").fetchone()[0]),
                    "events": int(backup.execute("SELECT COUNT(*) FROM kernel_events").fetchone()[0]),
                    "audit_entries": int(backup.execute("SELECT COUNT(*) FROM kernel_audit_log").fetchone()[0]),
                    "executions": int(backup.execute("SELECT COUNT(*) FROM kernel_executions").fetchone()[0]),
                }
                backup.commit()
            if integrity != "ok" or foreign_key_errors or not audit["ok"]:
                raise RuntimeError("SQLite backup verification failed")
            with target.open("rb+") as stream:
                os.fsync(stream.fileno())
            return {
                "ok": True, "path": str(target), "integrity": integrity,
                "foreign_key_errors": len(foreign_key_errors), "audit": audit,
                "counts": counts,
            }
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            if backup is not None:
                backup.close()
            if source is not None:
                source.close()

    @classmethod
    def restore_from_backup(
        cls, backup_path: str | Path, destination: str | Path
    ) -> dict[str, object]:
        """Restore a verified backup to a new file without overwriting existing data."""
        source_path = Path(backup_path).expanduser().resolve(strict=True)
        target = Path(destination).expanduser().resolve(strict=False)
        if not source_path.is_file():
            raise ValueError("backup source must be a regular file")
        if source_path == target:
            raise ValueError("restore destination must differ from the backup source")
        target.parent.mkdir(parents=True, exist_ok=True)
        source = sqlite3.connect(str(source_path), timeout=10)
        source.row_factory = sqlite3.Row
        source.execute("PRAGMA busy_timeout = 10000")
        try:
            integrity = str(source.execute("PRAGMA integrity_check").fetchone()[0])
            foreign_key_errors = source.execute("PRAGMA foreign_key_check").fetchall()
            audit = cls._audit_integrity_connection(source)
            if integrity != "ok" or foreign_key_errors or not audit["ok"]:
                raise ValueError("backup verification failed; restore refused")
        finally:
            source.close()

        descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)
        source = None
        restored = None
        try:
            source = sqlite3.connect(str(source_path), timeout=10)
            source.row_factory = sqlite3.Row
            restored = sqlite3.connect(str(target), timeout=10)
            restored.row_factory = sqlite3.Row
            source.backup(restored)
            integrity = str(restored.execute("PRAGMA integrity_check").fetchone()[0])
            foreign_key_errors = restored.execute("PRAGMA foreign_key_check").fetchall()
            audit = cls._audit_integrity_connection(restored)
            restored.commit()
            if integrity != "ok" or foreign_key_errors or not audit["ok"]:
                raise RuntimeError("restored database verification failed")
            with target.open("rb+") as stream:
                os.fsync(stream.fileno())
            return {
                "ok": True, "path": str(target), "integrity": integrity,
                "foreign_key_errors": len(foreign_key_errors), "audit": audit,
            }
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            if restored is not None:
                restored.close()
            if source is not None:
                source.close()

    def integrity_check(self) -> dict[str, object]:
        with self._lock:
            connection = self._connect()
            try:
                result = str(connection.execute("PRAGMA integrity_check").fetchone()[0])
                foreign_key_errors = connection.execute(
                    "PRAGMA foreign_key_check"
                ).fetchall()
                counts = {
                    "modules": int(connection.execute("SELECT COUNT(*) FROM kernel_modules").fetchone()[0]),
                    "grants": int(connection.execute("SELECT COUNT(*) FROM kernel_grants").fetchone()[0]),
                    "events": int(connection.execute("SELECT COUNT(*) FROM kernel_events").fetchone()[0]),
                    "audit_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_audit_log").fetchone()[0]),
                    "plugin_manifests": int(connection.execute("SELECT COUNT(*) FROM kernel_plugin_manifests").fetchone()[0]),
                    "executions": int(connection.execute("SELECT COUNT(*) FROM kernel_executions").fetchone()[0]),
                    "config_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_config").fetchone()[0]),
                }
            finally:
                connection.close()
        return {
            "ok": result == "ok" and not foreign_key_errors,
            "integrity": result,
            "foreign_key_errors": len(foreign_key_errors),
            "counts": counts,
        }

    def save_plugin_manifest(
        self, plugin_id: str, version: str, description: str, permissions: tuple[str, ...]
    ) -> None:
        encoded = json.dumps(permissions, separators=(",", ":"))
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_plugin_manifests(plugin_id, version, description, permissions)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(plugin_id) DO UPDATE SET
                   version=excluded.version, description=excluded.description,
                   permissions=excluded.permissions""",
                (plugin_id, version, description, encoded),
            )

    def delete_plugin_manifest(self, plugin_id: str) -> bool:
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM kernel_plugin_manifests WHERE plugin_id = ?", (plugin_id,)
            )
        return cursor.rowcount == 1

    def list_plugin_manifests(self) -> list[dict[str, object]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT plugin_id, version, description, permissions
                   FROM kernel_plugin_manifests ORDER BY plugin_id"""
            ).fetchall()
        return [
            {
                "plugin_id": row["plugin_id"],
                "version": row["version"],
                "description": row["description"],
                "permissions": tuple(json.loads(row["permissions"])),
            }
            for row in rows
        ]
