"""SQLite persistence for kernel module metadata and explicit grants."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any


class KernelStore:
    """Persist kernel metadata only; no module code or executable payloads."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(
                ":memory:", timeout=10, check_same_thread=False
            )
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        """Yield a managed SQLite connection; keep one connection for in-memory stores."""
        connection = self._memory_connection
        owns_connection = connection is None
        if connection is None:
            connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            if owns_connection:
                connection.close()

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            # SQLite DDL is not automatically grouped into a transaction by the
            # legacy sqlite3 transaction mode. Keep schema creation and migrations
            # atomic so a failed copy cannot leave kernel_grants_new behind.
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
            self._migrate_grants_foreign_key(connection)

    @staticmethod
    def _migrate_grants_foreign_key(connection: sqlite3.Connection) -> None:
        """Upgrade legacy grants to enforce module ownership at the database layer."""
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(kernel_grants)"
        ).fetchall()
        if any(
            row["table"] == "kernel_modules"
            and row["from"] == "module_id"
            and row["to"] == "module_id"
            and str(row["on_delete"]).upper() == "CASCADE"
            for row in foreign_keys
        ):
            return

        connection.execute(
            """CREATE TABLE kernel_grants_new (
                module_id TEXT NOT NULL,
                capability TEXT NOT NULL,
                PRIMARY KEY(module_id, capability),
                FOREIGN KEY(module_id) REFERENCES kernel_modules(module_id)
                    ON DELETE CASCADE
            )"""
        )
        # Copying intentionally fails on orphaned legacy grants. Silently dropping
        # them would hide an integrity defect during an ostensibly safe migration.
        connection.execute(
            """INSERT INTO kernel_grants_new(module_id, capability)
               SELECT module_id, capability FROM kernel_grants"""
        )
        connection.execute("DROP TABLE kernel_grants")
        connection.execute("ALTER TABLE kernel_grants_new RENAME TO kernel_grants")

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

    def append_event(
        self, event_id: str, event_name: str, payload: dict[str, object], occurred_at: str,
        actor_id: str = "system",
    ) -> bool:
        if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 200:
            raise ValueError("actor_id must be a non-empty string of at most 200 characters")
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            integrity = self._verify_audit_connection(connection)
            if not integrity["ok"]:
                raise RuntimeError("kernel audit integrity check failed; refusing event append")
            existing = connection.execute(
                """SELECT e.event_name, e.payload, e.occurred_at, a.actor_id,
                          a.event_id AS audit_event_id
                   FROM kernel_events e
                   LEFT JOIN kernel_audit_log a ON a.event_id=e.event_id
                   WHERE e.event_id=?""",
                (event_id,),
            ).fetchone()
            if existing is not None:
                if existing["audit_event_id"] is None:
                    raise RuntimeError("event_id already exists without its audit record")
                if (
                    existing["event_name"] != event_name
                    or existing["payload"] != encoded
                    or existing["occurred_at"] != occurred_at
                    or existing["actor_id"] != actor_id
                ):
                    raise ValueError("event_id already exists with different audit content")
                return False
            connection.execute(
                """INSERT INTO kernel_events(event_id, event_name, payload, occurred_at)
                   VALUES (?, ?, ?, ?)""",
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
            canonical = json.dumps(audit_body, sort_keys=True, separators=(",", ":"), default=str)
            entry_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            connection.execute(
                """INSERT INTO kernel_audit_log
                   (event_id, actor_id, action, payload, occurred_at, previous_hash, entry_hash)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (event_id, actor_id, event_name, encoded, occurred_at, previous_hash, entry_hash),
            )
            return True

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

    def _verify_audit_connection(
        self, connection: sqlite3.Connection
    ) -> dict[str, object]:
        """Verify audit hashes and the event-journal pairing inside the caller's transaction."""
        rows = connection.execute(
            """SELECT a.audit_seq, a.event_id, a.actor_id, a.action, a.payload,
                      a.occurred_at, a.previous_hash, a.entry_hash,
                      e.event_name, e.payload AS event_payload,
                      e.occurred_at AS event_occurred_at
               FROM kernel_audit_log a
               LEFT JOIN kernel_events e ON e.event_id = a.event_id
               ORDER BY a.audit_seq ASC"""
        ).fetchall()
        event_count = int(connection.execute(
            "SELECT COUNT(*) FROM kernel_events"
        ).fetchone()[0])
        expected_previous = "0" * 64
        for row in rows:
            if (
                row["event_name"] is None
                or row["event_name"] != row["action"]
                or row["event_payload"] != row["payload"]
                or row["event_occurred_at"] != row["occurred_at"]
            ):
                return {
                    "ok": False, "entries": len(rows),
                    "invalid_sequence": row["audit_seq"],
                    "reason": "event_audit_mismatch",
                }
            body = {
                "event_id": row["event_id"], "actor_id": row["actor_id"],
                "action": row["action"], "payload": json.loads(row["payload"]),
                "occurred_at": row["occurred_at"], "previous_hash": row["previous_hash"],
            }
            canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
            calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if row["previous_hash"] != expected_previous or row["entry_hash"] != calculated:
                return {
                    "ok": False, "entries": len(rows),
                    "invalid_sequence": row["audit_seq"], "reason": "hash_chain_invalid",
                }
            expected_previous = row["entry_hash"]
        if event_count != len(rows):
            return {
                "ok": False, "entries": len(rows), "invalid_sequence": None,
                "reason": "unpaired_event_or_audit_entry",
            }
        return {
            "ok": True, "entries": len(rows), "invalid_sequence": None, "reason": None,
        }

    def audit_integrity(self) -> dict[str, object]:
        """Check the audit chain and event journal using one consistent database snapshot."""
        with self._lock, self._connect() as connection:
            return self._verify_audit_connection(connection)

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
        """Check SQLite pages and relational constraints in one consistent snapshot."""
        with self._lock, self._connect() as connection:
            integrity_rows = [
                str(row[0])
                for row in connection.execute("PRAGMA integrity_check").fetchall()
            ]
            integrity_ok = integrity_rows == ["ok"]
            result = "; ".join(integrity_rows)
            foreign_key_rows = connection.execute("PRAGMA foreign_key_check").fetchall()
            foreign_key_violations = [
                {
                    "table": str(row["table"]),
                    "rowid": row["rowid"],
                    "parent": str(row["parent"]),
                    "foreign_key_index": int(row["fkid"]),
                }
                for row in foreign_key_rows
            ]
            counts = {
                "modules": int(connection.execute("SELECT COUNT(*) FROM kernel_modules").fetchone()[0]),
                "grants": int(connection.execute("SELECT COUNT(*) FROM kernel_grants").fetchone()[0]),
                "events": int(connection.execute("SELECT COUNT(*) FROM kernel_events").fetchone()[0]),
                "audit_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_audit_log").fetchone()[0]),
                "plugin_manifests": int(connection.execute("SELECT COUNT(*) FROM kernel_plugin_manifests").fetchone()[0]),
                "config_entries": int(connection.execute("SELECT COUNT(*) FROM kernel_config").fetchone()[0]),
            }
        return {
            "ok": integrity_ok and not foreign_key_violations,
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
