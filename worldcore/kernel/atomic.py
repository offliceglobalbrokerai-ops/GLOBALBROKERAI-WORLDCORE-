"""Atomic kernel state plus audit persistence helpers."""

from __future__ import annotations

import hashlib
import json


def persist_mutation(
    store, operation: tuple, event_id: str, event_name: str,
    payload: dict[str, object], occurred_at: str, actor_id: str = "system",
) -> bool:
    """Commit one lifecycle mutation and its audit/event rows in one SQLite transaction."""
    if not isinstance(actor_id, str) or not actor_id.strip() or len(actor_id) > 200:
        raise ValueError("actor_id must be a non-empty string of at most 200 characters")
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    with store._lock, store._connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        integrity = store._verify_audit_connection(connection)
        if not integrity["ok"]:
            raise RuntimeError("kernel audit integrity check failed; refusing mutation")
        existing = connection.execute(
            """SELECT e.event_name, e.payload, e.occurred_at,
                      a.actor_id, a.occurred_at AS audit_occurred_at,
                      a.event_id AS audit_event_id
               FROM kernel_events e LEFT JOIN kernel_audit_log a ON a.event_id=e.event_id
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
                or existing["audit_occurred_at"] != occurred_at
                or existing["actor_id"] != actor_id
            ):
                raise ValueError("event_id already exists with different audit content")
            return False

        action, *args = operation
        if action == "save_module":
            module_id, version, state, dependencies = args
            connection.execute(
                """INSERT INTO kernel_modules(module_id, version, state, dependencies)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(module_id) DO UPDATE SET version=excluded.version,
                   state=excluded.state, dependencies=excluded.dependencies""",
                (module_id, version, state, json.dumps(dependencies, separators=(",", ":"))),
            )
        elif action == "save_grant":
            connection.execute(
                "INSERT OR IGNORE INTO kernel_grants(module_id, capability) VALUES (?, ?)",
                tuple(args),
            )
        elif action == "delete_grant":
            connection.execute(
                "DELETE FROM kernel_grants WHERE module_id=? AND capability=?", tuple(args)
            )
        elif action == "delete_module":
            module_id = args[0]
            connection.execute("DELETE FROM kernel_grants WHERE module_id=?", (module_id,))
            connection.execute("DELETE FROM kernel_modules WHERE module_id=?", (module_id,))
        elif action == "register_plugin":
            plugin_id, version, description, permissions, state, dependencies = args
            connection.execute(
                """INSERT INTO kernel_plugin_manifests(plugin_id, version, description, permissions)
                   VALUES (?, ?, ?, ?)""",
                (plugin_id, version, description, json.dumps(permissions, separators=(",", ":"))),
            )
            connection.execute(
                """INSERT INTO kernel_modules(module_id, version, state, dependencies)
                   VALUES (?, ?, ?, ?)""",
                (plugin_id, version, state, json.dumps(dependencies, separators=(",", ":"))),
            )
        elif action == "delete_plugin":
            plugin_id = args[0]
            connection.execute("DELETE FROM kernel_grants WHERE module_id=?", (plugin_id,))
            connection.execute("DELETE FROM kernel_plugin_manifests WHERE plugin_id=?", (plugin_id,))
            connection.execute("DELETE FROM kernel_modules WHERE module_id=?", (plugin_id,))
        elif action == "save_config":
            key, value, updated_at = args
            encoded_value = json.dumps(
                value, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
            connection.execute(
                """INSERT INTO kernel_config(config_key, config_value, updated_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(config_key) DO UPDATE SET
                   config_value=excluded.config_value, updated_at=excluded.updated_at""",
                (key, encoded_value, updated_at),
            )
        elif action == "delete_config":
            cursor = connection.execute(
                "DELETE FROM kernel_config WHERE config_key = ?", (args[0],)
            )
            if cursor.rowcount != 1:
                return False
        else:
            raise ValueError(f"unsupported kernel mutation: {action}")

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
            """INSERT INTO kernel_events(event_id, event_name, payload, occurred_at)
               VALUES (?, ?, ?, ?)""",
            (event_id, event_name, encoded, occurred_at),
        )
        connection.execute(
            """INSERT INTO kernel_audit_log
               (event_id, actor_id, action, payload, occurred_at, previous_hash, entry_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (event_id, actor_id, event_name, encoded, occurred_at, previous_hash, entry_hash),
        )
        return True
