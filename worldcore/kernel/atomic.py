"""Atomic kernel state plus audit persistence helpers."""

from __future__ import annotations

import hashlib
import json
import re


_MODULE_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_CAPABILITY_ID = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_CONFIG_KEY = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_FORBIDDEN_CONFIG_PARTS = (
    "secret", "password", "token", "credential", "private", "api_key", "apikey"
)


def _validate_identifier(value: object, pattern: re.Pattern[str], label: str) -> str:
    if not isinstance(value, str) or len(value) > 128 or not pattern.fullmatch(value):
        raise ValueError(f"{label} must be a valid lowercase identifier")
    return value


def _validate_dependencies(module_id: str, value: object) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)) or len(value) > 64:
        raise ValueError("dependencies must contain at most 64 module identifiers")
    dependencies = tuple(
        _validate_identifier(item, _MODULE_ID, "dependency") for item in value
    )
    if len(set(dependencies)) != len(dependencies) or module_id in dependencies:
        raise ValueError("dependencies must be unique and cannot include the module itself")
    return dependencies


def _validate_config_value(value: object) -> None:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if len(encoded.encode("utf-8")) > 8192:
        raise ValueError("configuration value exceeds 8 KiB")

    def inspect(item: object) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                lowered = str(key).lower()
                if any(part in lowered for part in _FORBIDDEN_CONFIG_PARTS):
                    raise ValueError("secret-like fields are not allowed in kernel config")
                inspect(child)
        elif isinstance(item, list):
            for child in item:
                inspect(child)
        elif isinstance(item, str):
            lowered = item.lower()
            if lowered.startswith(("bearer ", "ghp_", "github_pat_", "sk-")):
                raise ValueError("credential-like values are not allowed in kernel config")

    inspect(value)


def _validate_mutation_contract(
    operation: tuple, event_name: str, payload: dict[str, object]
) -> tuple[str, tuple]:
    if not isinstance(operation, tuple) or not operation or not isinstance(operation[0], str):
        raise ValueError("kernel mutation operation must be a non-empty tuple")
    action, *args = operation
    expected_payload: dict[str, object]

    if action == "save_module":
        if len(args) != 4:
            raise ValueError("save_module requires module_id, version, state and dependencies")
        module_id, version, state, raw_dependencies = args
        _validate_identifier(module_id, _MODULE_ID, "module_id")
        if not isinstance(version, str) or not version.strip() or len(version) > 128:
            raise ValueError("version must be non-empty text of at most 128 characters")
        states = {
            "kernel.module.registered": "registered",
            "kernel.module.enabled": "enabled",
            "kernel.module.disabled": "disabled",
            "kernel.plugin.enabled": "enabled",
            "kernel.plugin.disabled": "disabled",
        }
        if event_name not in states or state != states[event_name]:
            raise ValueError("save_module state does not match its audit event")
        _validate_dependencies(module_id, raw_dependencies)
        if event_name == "kernel.module.registered":
            expected_payload = {"module_id": module_id, "version": version}
        elif event_name.startswith("kernel.plugin."):
            expected_payload = {"plugin_id": module_id}
        else:
            expected_payload = {"module_id": module_id}
    elif action in ("save_grant", "delete_grant"):
        if len(args) != 2:
            raise ValueError(f"{action} requires module_id and capability")
        module_id = _validate_identifier(args[0], _MODULE_ID, "module_id")
        capability = _validate_identifier(args[1], _CAPABILITY_ID, "capability")
        expected_event = (
            "kernel.capability.granted" if action == "save_grant"
            else "kernel.capability.revoked"
        )
        if event_name != expected_event:
            raise ValueError(f"{action} does not match its audit event")
        expected_payload = {"module_id": module_id, "capability": capability}
    elif action in ("delete_module", "delete_plugin"):
        if len(args) != 1:
            raise ValueError(f"{action} requires exactly one identifier")
        identifier = _validate_identifier(args[0], _MODULE_ID, "module_id")
        expected_event = (
            "kernel.module.unregistered" if action == "delete_module"
            else "kernel.plugin.unregistered"
        )
        if event_name != expected_event:
            raise ValueError(f"{action} does not match its audit event")
        expected_payload = {"module_id": identifier} if action == "delete_module" else {
            "plugin_id": identifier
        }
    elif action == "register_plugin":
        if len(args) != 6:
            raise ValueError("register_plugin requires six manifest fields")
        plugin_id, version, description, raw_permissions, state, raw_dependencies = args
        _validate_identifier(plugin_id, _MODULE_ID, "plugin_id")
        if not isinstance(version, str) or not version.strip() or len(version) > 128:
            raise ValueError("plugin version must be non-empty text of at most 128 characters")
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError("plugin description must be text of at most 500 characters")
        if not isinstance(raw_permissions, (tuple, list)) or len(raw_permissions) > 64:
            raise ValueError("plugin permissions must contain at most 64 capabilities")
        permissions = tuple(
            _validate_identifier(item, _CAPABILITY_ID, "permission")
            for item in raw_permissions
        )
        if len(set(permissions)) != len(permissions):
            raise ValueError("plugin permissions must be unique")
        if state != "registered" or event_name != "kernel.plugin.registered":
            raise ValueError("plugin registration must begin in registered state")
        _validate_dependencies(plugin_id, raw_dependencies)
        expected_payload = {"plugin_id": plugin_id}
    elif action == "save_config":
        if len(args) != 3:
            raise ValueError("save_config requires key, value and updated_at")
        key, value, updated_at = args
        if (
            not isinstance(key, str) or len(key) > 100 or not _CONFIG_KEY.fullmatch(key)
            or any(part in key for part in _FORBIDDEN_CONFIG_PARTS)
        ):
            raise ValueError("configuration key is invalid or secret-like")
        _validate_config_value(value)
        if not isinstance(updated_at, str) or not updated_at or len(updated_at) > 64:
            raise ValueError("configuration timestamp is invalid")
        if event_name != "kernel.config.updated":
            raise ValueError("save_config does not match its audit event")
        expected_payload = {"key": key}
    elif action == "delete_config":
        if len(args) != 1:
            raise ValueError("delete_config requires exactly one key")
        key = args[0]
        if (
            not isinstance(key, str) or len(key) > 100 or not _CONFIG_KEY.fullmatch(key)
            or any(part in key for part in _FORBIDDEN_CONFIG_PARTS)
        ):
            raise ValueError("configuration key is invalid or secret-like")
        if event_name != "kernel.config.deleted":
            raise ValueError("delete_config does not match its audit event")
        expected_payload = {"key": key}
    else:
        raise ValueError(f"unsupported kernel mutation: {action}")

    if payload != expected_payload:
        raise ValueError("mutation fields do not match the audit event payload")
    return action, tuple(args)


def _validate_database_preconditions(connection, action: str, args: tuple, event_name: str) -> None:
    if action in ("save_module", "register_plugin"):
        if action == "save_module":
            module_id, version, _state, raw_dependencies = args
            is_registration = event_name == "kernel.module.registered"
            is_plugin_event = event_name.startswith("kernel.plugin.")
        else:
            module_id, version, _description, _permissions, _state, raw_dependencies = args
            is_registration = True
            is_plugin_event = True

        dependencies = _validate_dependencies(module_id, raw_dependencies)
        for dependency in dependencies:
            if connection.execute(
                "SELECT 1 FROM kernel_modules WHERE module_id = ?", (dependency,)
            ).fetchone() is None:
                raise ValueError(f"unknown persisted module dependency: {dependency}")

        current = connection.execute(
            "SELECT version, state, dependencies FROM kernel_modules WHERE module_id = ?",
            (module_id,),
        ).fetchone()
        manifest = connection.execute(
            "SELECT permissions FROM kernel_plugin_manifests WHERE plugin_id = ?",
            (module_id,),
        ).fetchone()
        if is_registration:
            if current is not None or manifest is not None:
                raise ValueError(f"module already exists in persistent state: {module_id}")
        else:
            if current is None:
                raise KeyError(f"module is not registered in persistent state: {module_id}")
            persisted_dependencies = tuple(json.loads(current["dependencies"]))
            if current["version"] != version or persisted_dependencies != dependencies:
                raise ValueError(
                    "module update cannot change its persisted identity or dependencies"
                )
            if bool(manifest) != is_plugin_event:
                raise ValueError("module event type does not match persisted plugin identity")
        return

    if action in ("save_grant", "delete_grant"):
        module_id, capability = args
        if connection.execute(
            "SELECT 1 FROM kernel_modules WHERE module_id = ?", (module_id,)
        ).fetchone() is None:
            raise KeyError(f"capability grant references unknown module: {module_id}")
        manifest = connection.execute(
            "SELECT permissions FROM kernel_plugin_manifests WHERE plugin_id = ?",
            (module_id,),
        ).fetchone()
        if manifest is not None and capability not in json.loads(manifest["permissions"]):
            raise ValueError("plugin capability is not declared in its persisted manifest")
        if action == "delete_grant" and connection.execute(
            "SELECT 1 FROM kernel_grants WHERE module_id = ? AND capability = ?",
            (module_id, capability),
        ).fetchone() is None:
            raise ValueError("cannot revoke a capability grant that is not persisted")
        return

    if action in ("delete_module", "delete_plugin"):
        module_id = args[0]
        current = connection.execute(
            "SELECT state FROM kernel_modules WHERE module_id = ?", (module_id,)
        ).fetchone()
        if current is None:
            raise KeyError(f"module is not registered in persistent state: {module_id}")
        if current["state"] == "enabled":
            raise ValueError("disable the module before removing it")
        manifest = connection.execute(
            "SELECT 1 FROM kernel_plugin_manifests WHERE plugin_id = ?", (module_id,)
        ).fetchone()
        if (action == "delete_plugin") != (manifest is not None):
            raise ValueError("module removal operation does not match plugin manifest state")
        for row in connection.execute(
            "SELECT module_id, dependencies FROM kernel_modules WHERE module_id != ?",
            (module_id,),
        ).fetchall():
            if module_id in json.loads(row["dependencies"]):
                raise ValueError(
                    f"cannot remove module while {row['module_id']} depends on it"
                )


def persist_mutation(
    store, operation: tuple, event_id: str, event_name: str,
    payload: dict[str, object], occurred_at: str, actor_id: str = "system",
) -> bool:
    """Commit one lifecycle mutation and its audit/event rows in one SQLite transaction."""
    action, args = _validate_mutation_contract(operation, event_name, payload)
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with store._lock, store._connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        integrity = store._verify_audit_connection(connection)
        if not integrity["ok"]:
            raise RuntimeError("kernel audit integrity check failed; refusing mutation")
        existing = connection.execute(
            """SELECT e.event_name, e.payload, a.actor_id, a.event_id AS audit_event_id
               FROM kernel_events e LEFT JOIN kernel_audit_log a ON a.event_id=e.event_id
               WHERE e.event_id=?""",
            (event_id,),
        ).fetchone()
        if existing is not None:
            if existing["audit_event_id"] is None:
                raise RuntimeError("event_id already exists without its audit record")
            if (existing["event_name"] != event_name or existing["payload"] != encoded
                    or existing["actor_id"] != actor_id):
                raise ValueError("event_id already exists with different audit content")
            return False

        _validate_database_preconditions(connection, action, args, event_name)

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
            connection.execute(
                "DELETE FROM kernel_plugin_manifests WHERE plugin_id=?", (plugin_id,)
            )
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
        canonical = json.dumps(
            audit_body, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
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
