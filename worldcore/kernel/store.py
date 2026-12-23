"""SQLite persistence for kernel module metadata and explicit grants."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any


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
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA busy_timeout = 10000")
        # SQLite disables foreign-key enforcement by default on every connection.
        # Enable it before any transaction so retry/dependency relationships are
        # enforced consistently by the database, not only by application checks.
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
                    dependencies TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS kernel_grants (
                    module_id TEXT NOT NULL,
                    capability TEXT NOT NULL,
                    PRIMARY KEY(module_id, capability)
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
            for column in ("owner_token", "heartbeat_at", "lease_expires_at"):
                if column not in execution_columns:
                    connection.execute(
                        f"ALTER TABLE kernel_executions ADD COLUMN {column} TEXT"
                    )
            execution_schema = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='kernel_executions'"
            ).fetchone()
            if execution_schema is not None and "'cancelled'" not in str(execution_schema["sql"]):
                # Rebuild the parent table without orphaning existing foreign-key
                # child rows. SQLite rewrites child references on table rename, so
                # snapshot and drop the child tables first, then recreate them.
                retry_rows = []
                dependency_rows = []
                existing_tables = {
                    row["name"] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                if "kernel_execution_retries" in existing_tables:
                    retry_rows = connection.execute(
                        "SELECT parent_execution_id,retry_execution_id,created_at FROM kernel_execution_retries"
                    ).fetchall()
                    connection.execute("DROP TABLE kernel_execution_retries")
                if "kernel_execution_dependencies" in existing_tables:
                    dependency_rows = connection.execute(
                        "SELECT execution_id,depends_on_execution_id,created_at FROM kernel_execution_dependencies"
                    ).fetchall()
                    connection.execute("DROP TABLE kernel_execution_dependencies")
                connection.execute("ALTER TABLE kernel_executions RENAME TO kernel_executions_legacy")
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
                        owner_token TEXT,
                        heartbeat_at TEXT,
                        lease_expires_at TEXT
                    )"""
                )
                connection.execute(
                    """INSERT INTO kernel_executions
                       (execution_id,tenant_id,module_id,status,request_hash,result,error_code,
                        created_at,updated_at,owner_token,heartbeat_at,lease_expires_at)
                       SELECT execution_id,tenant_id,module_id,status,request_hash,result,
                              error_code,created_at,updated_at,owner_token,heartbeat_at,lease_expires_at
                       FROM kernel_executions_legacy"""
                )
                connection.execute("DROP TABLE kernel_executions_legacy")
                connection.execute(
                    """CREATE TABLE kernel_execution_retries (
                        parent_execution_id TEXT PRIMARY KEY,
                        retry_execution_id TEXT NOT NULL UNIQUE,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY(parent_execution_id) REFERENCES kernel_executions(execution_id),
                        FOREIGN KEY(retry_execution_id) REFERENCES kernel_executions(execution_id)
                    )"""
                )
                connection.execute(
                    """CREATE TABLE kernel_execution_dependencies (
                        execution_id TEXT NOT NULL,
                        depends_on_execution_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY(execution_id, depends_on_execution_id),
                        CHECK(execution_id <> depends_on_execution_id),
                        FOREIGN KEY(execution_id) REFERENCES kernel_executions(execution_id),
                        FOREIGN KEY(depends_on_execution_id) REFERENCES kernel_executions(execution_id)
                    )"""
                )
                if retry_rows:
                    connection.executemany(
                        "INSERT INTO kernel_execution_retries (parent_execution_id,retry_execution_id,created_at) VALUES (?,?,?)",
                        [tuple(row) for row in retry_rows],
                    )
                if dependency_rows:
                    connection.executemany(
                        "INSERT INTO kernel_execution_dependencies (execution_id,depends_on_execution_id,created_at) VALUES (?,?,?)",
                        [tuple(row) for row in dependency_rows],
                    )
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
                """CREATE TABLE IF NOT EXISTS kernel_plugin_manifests (
                    plugin_id TEXT PRIMARY KEY,
                    version TEXT NOT NULL,
                    description TEXT NOT NULL,
                    permissions TEXT NOT NULL
                )"""
            )

    def save_module(
        self, module_id: str, version: str, state: str, dependencies: tuple[str, ...]
    ) -> None:
        encoded = json.dumps(dependencies, separators=(",", ":"))
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO kernel_modules(module_id, version, state, dependencies)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(module_id) DO UPDATE SET
                   version=excluded.version, state=excluded.state,
                   dependencies=excluded.dependencies""",
                (module_id, version, state, encoded),
            )

    def list_modules(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT module_id, version, state, dependencies FROM kernel_modules ORDER BY module_id"
            ).fetchall()
        return [
            {
                "module_id": row["module_id"],
                "version": row["version"],
                "state": row["state"],
                "dependencies": tuple(json.loads(row["dependencies"])),
            }
            for row in rows
        ]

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

    def delete_module(self, module_id: str) -> bool:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM kernel_grants WHERE module_id = ?", (module_id,))
            cursor = connection.execute(
                "DELETE FROM kernel_modules WHERE module_id = ?", (module_id,)
            )
        return cursor.rowcount == 1

    @staticmethod
    def _append_event_connection(
        connection: sqlite3.Connection, event_id: str, event_name: str,
        payload: dict[str, object], occurred_at: str, actor_id: str,
    ) -> bool:
        """Append the event projection and hash-linked audit row in the caller's transaction."""
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        event = connection.execute(
            "SELECT event_name,payload,occurred_at FROM kernel_events WHERE event_id=?",
            (event_id,),
        ).fetchone()
        audit = connection.execute(
            "SELECT actor_id,action,payload,occurred_at FROM kernel_audit_log WHERE event_id=?",
            (event_id,),
        ).fetchone()
        if event is not None or audit is not None:
            if (
                event is not None and audit is not None
                and event["event_name"] == event_name
                and event["payload"] == encoded
                and event["occurred_at"] == occurred_at
                and audit["actor_id"] == actor_id
                and audit["action"] == event_name
                and audit["payload"] == encoded
                and audit["occurred_at"] == occurred_at
            ):
                return False
            raise ValueError("event_id already exists with different or incomplete audit content")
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
            "event_id": event_id,
            "actor_id": actor_id,
            "action": event_name,
            "payload": json.loads(encoded),
            "occurred_at": occurred_at,
            "previous_hash": previous_hash,
        }
        canonical = json.dumps(audit_body, sort_keys=True, separators=(",", ":"))
        entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        connection.execute(
            """INSERT INTO kernel_audit_log
               (event_id,actor_id,action,payload,occurred_at,previous_hash,entry_hash)
               VALUES (?,?,?,?,?,?,?)""",
            (event_id, actor_id, event_name, encoded, occurred_at, previous_hash, entry_hash),
        )
        return True

    def append_event(
        self, event_id: str, event_name: str, payload: dict[str, object], occurred_at: str,
        actor_id: str = "system",
    ) -> bool:
        if not isinstance(payload, dict):
            raise ValueError("event payload must be a JSON object")
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 256:
            raise ValueError("event_id must be a non-empty string of at most 256 characters")
        if not isinstance(event_name, str) or not event_name.strip() or len(event_name) > 160:
            raise ValueError("event_name must be a non-empty string of at most 160 characters")
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 256:
            raise ValueError("actor_id must be a non-empty string of at most 256 characters")
        _validate_timestamp(occurred_at, "occurred_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            return self._append_event_connection(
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

    def audit_integrity(self) -> dict[str, object]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT audit_seq, event_id, actor_id, action, payload, occurred_at,
                          previous_hash, entry_hash
                   FROM kernel_audit_log ORDER BY audit_seq ASC"""
            ).fetchall()
        expected_previous = "0" * 64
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
            expected_previous = row["entry_hash"]
        return {"ok": True, "entries": len(rows), "invalid_sequence": None}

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
        request_hash: str, created_at: str,
    ) -> bool:
        """Create an idempotent execution record; reject ID reuse with different input."""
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
            connection.execute(
                """INSERT INTO kernel_executions
                   (execution_id,tenant_id,module_id,status,request_hash,created_at,updated_at)
                   VALUES (?,?,?,'queued',?,?,?)""",
                (execution_id, tenant_id, module_id, request_hash, created_at, created_at),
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
    ) -> bool:
        _validate_timestamp(updated_at, "updated_at")
        allowed_transitions = {
            "queued": {"running", "interrupted"},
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
            cursor = connection.execute(
                """UPDATE kernel_executions SET status=?,result=?,error_code=?,updated_at=?
                   WHERE execution_id=? AND status=?""",
                (status, encoded, error_code, updated_at, execution_id, expected_status),
            )
            return cursor.rowcount == 1

    def transition_execution_owned(
        self, execution_id: str, owner_token: str, expected_status: str, status: str,
        updated_at: str, *, result: dict[str, object] | None = None,
        error_code: str | None = None,
    ) -> bool:
        """Apply a state transition only while the caller owns an unexpired lease."""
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
            return cursor.rowcount == 1

    def transition_execution_owned_with_event(
        self, execution_id: str, owner_token: str, expected_status: str, status: str,
        updated_at: str, *, event_id: str, event_name: str,
        event_payload: dict[str, object], actor_id: str,
        result: dict[str, object] | None = None, error_code: str | None = None,
    ) -> bool:
        """Commit a lease-owned terminal state and its event/audit projection atomically."""
        if not isinstance(owner_token, str) or not owner_token.strip() or len(owner_token) > 256:
            raise ValueError("owner_token must be a non-empty string of at most 256 characters")
        _validate_timestamp(updated_at, "updated_at")
        if expected_status != "running" or status not in {
            "succeeded", "failed", "cancelled", "interrupted"
        }:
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
        if not isinstance(event_payload, dict):
            raise ValueError("event_payload must be a JSON object")
        if not isinstance(event_id, str) or not event_id.strip() or len(event_id) > 256:
            raise ValueError("event_id must be a non-empty string of at most 256 characters")
        if not isinstance(event_name, str) or not event_name.strip() or len(event_name) > 160:
            raise ValueError("event_name must be a non-empty string of at most 160 characters")
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 256:
            raise ValueError("actor_id must be a non-empty string of at most 256 characters")
        encoded_result = (
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
            if result is not None else None
        )
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE kernel_executions
                   SET status=?,result=?,error_code=?,updated_at=?,
                       owner_token=NULL,lease_expires_at=NULL
                   WHERE execution_id=? AND status='running' AND owner_token=?
                     AND lease_expires_at IS NOT NULL
                     AND julianday(lease_expires_at)>julianday(?)""",
                (status, encoded_result, error_code, updated_at, execution_id, owner_token, updated_at),
            )
            if cursor.rowcount != 1:
                return False
            self._append_event_connection(
                connection, event_id, event_name, event_payload, updated_at, actor_id
            )
            return True

    def claim_execution(
        self, execution_id: str, owner_token: str, heartbeat_at: str, lease_expires_at: str,
    ) -> bool:
        """Atomically claim queued work for one owner with a bounded lease."""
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
                   SET status='running', owner_token=?, heartbeat_at=?,
                       lease_expires_at=?, updated_at=?
                   WHERE execution_id=? AND status='queued' AND owner_token IS NULL""",
                (owner_token, heartbeat_at, lease_expires_at, heartbeat_at, execution_id),
            )
            return cursor.rowcount == 1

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
            "owner_token": row["owner_token"],
            "heartbeat_at": row["heartbeat_at"],
            "lease_expires_at": row["lease_expires_at"],
        } for row in rows]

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
            "updated_at": row["updated_at"], "owner_token": row["owner_token"],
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

    def recover_interrupted_executions(self, updated_at: str, *, older_than: str) -> int:
        """Mark only stale in-flight work interrupted; never replay it automatically."""
        _validate_timestamp(older_than, "older_than")
        _validate_timestamp(updated_at, "updated_at")
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                """UPDATE kernel_executions SET status='interrupted',
                   error_code='process_restart',updated_at=?,
                   owner_token=NULL,lease_expires_at=NULL
                   WHERE status IN ('queued','running')
                   AND (
                     (lease_expires_at IS NOT NULL
                      AND julianday(lease_expires_at) IS NOT NULL
                      AND julianday(lease_expires_at) < julianday(?))
                     OR
                     (lease_expires_at IS NULL
                      AND julianday(updated_at) IS NOT NULL
                      AND julianday(updated_at) < julianday(?))
                   )""",
                (updated_at, updated_at, older_than),
            )
            return cursor.rowcount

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

    def integrity_check(self) -> dict[str, object]:
        with self._lock, self._connect() as connection:
            result = str(connection.execute("PRAGMA quick_check").fetchone()[0])
            # quick_check does not report foreign-key violations. Check them
            # separately so legacy databases with orphaned rows cannot be
            # reported as fully healthy.
            foreign_key_violations = [
                dict(row) for row in connection.execute("PRAGMA foreign_key_check").fetchall()
            ]
            counts = {
                "modules": int(connection.execute("SELECT COUNT(*) FROM kernel_modules").fetchone()[0]),
                "grants": int(connection.execute("SELECT COUNT(*) FROM kernel_grants").fetchone()[0]),
                "events": int(connection.execute("SELECT COUNT(*) FROM kernel_events").fetchone()[0]),
                "audit_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_audit_log").fetchone()[0]),
                "plugin_manifests": int(connection.execute("SELECT COUNT(*) FROM kernel_plugin_manifests").fetchone()[0]),
                "executions": int(connection.execute("SELECT COUNT(*) FROM kernel_executions").fetchone()[0]),
                "config_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_config").fetchone()[0]),
            }
        return {
            "ok": result == "ok" and not foreign_key_violations,
            "integrity": result,
            "foreign_key_violations": foreign_key_violations,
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
