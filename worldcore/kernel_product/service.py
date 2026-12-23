"""Read-only product facade over the existing WORLDCORE kernel package."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SENSITIVE_KEY_PARTS = (
    "password", "passwd", "secret", "token", "credential", "private_key",
    "api_key", "apikey", "access_key", "accesskey", "privatekey",
    "authorization", "cookie",
)


def _redact_sensitive(value: Any) -> Any:
    """Return a JSON-safe copy with credential-like fields redacted."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            normalized = str(key).casefold().replace("-", "_")
            if any(part in normalized for part in _SENSITIVE_KEY_PARTS):
                cleaned[key] = "[REDACTED]"
            else:
                cleaned[key] = _redact_sensitive(item)
        return cleaned
    if isinstance(value, list):
        return [_redact_sensitive(item) for item in value]
    if isinstance(value, tuple):
        return [_redact_sensitive(item) for item in value]
    return value


def execution_lease_state(execution: dict, *, now: datetime | None = None) -> str:
    """Describe persisted lease expiry without claiming a worker process is alive."""
    if execution.get("status") != "running":
        return "—"
    expiry = execution.get("lease_expires_at")
    if not isinstance(expiry, str) or not expiry.strip():
        return "UNKNOWN"
    try:
        parsed = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
    except ValueError:
        return "UNKNOWN"
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return "UNKNOWN"
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    return "EXPIRED" if parsed <= current else "VALID"


@dataclass(frozen=True)
class Component:
    name: str
    path: str
    present: bool
    purpose: str


_COMPONENTS = (
    ("Kernel runtime", "runtime.py", "Coordinates kernel runtime lifecycle."),
    ("Module registry", "registry.py", "Tracks registered kernel modules."),
    ("Execution gateway", "execution.py", "Defines the guarded execution request boundary."),
    ("Supervisor", "supervisor.py", "Tracks execution supervision and lifecycle."),
    ("Health monitor", "health.py", "Reports kernel health information."),
    ("Durable store", "store.py", "Persists kernel state and recovery metadata."),
    (
        "Linux sandbox profile",
        "linux_sandbox_profile.py",
        "Describes Linux sandbox configuration; not proof of isolation.",
    ),
    ("Linux seccomp", "linux_seccomp.py", "Contains Linux syscall-filter support."),
)


class KernelProduct:
    """Safe inspection interface for kernel source and its existing SQLite store."""

    def __init__(
        self,
        kernel_dir: str | Path | None = None,
        database_path: str | Path | None = None,
    ) -> None:
        if kernel_dir is None:
            kernel_dir = Path(__file__).resolve().parents[1] / "kernel"
        if database_path is None:
            database_path = os.environ.get("WORLDCORE_KERNEL_DB", "data/worldcore.db")
        self.kernel_dir = Path(kernel_dir)
        self.database_path = Path(database_path).expanduser()

    def components(self) -> list[Component]:
        return [
            Component(
                name=name,
                path=str(self.kernel_dir / filename),
                present=(self.kernel_dir / filename).is_file(),
                purpose=purpose,
            )
            for name, filename, purpose in _COMPONENTS
        ]

    def status(self, *, tenant_id: str | None = None, tenant_scope: bool = False) -> dict[str, Any]:
        components = self.components()
        present = sum(component.present for component in components)
        database = self.database_snapshot(tenant_id=tenant_id, tenant_scope=tenant_scope)
        return {
            "product": "GLOBALBROKERAI Kernel Core",
            "version": "0.1.0",
            "status": (
                "ready_for_local_inspection"
                if present == len(components)
                else "incomplete"
            ),
            "components_present": present,
            "components_expected": len(components),
            "components": [asdict(component) for component in components],
            "database": {
                "path": str(self.database_path),
                "available": database["available"],
                "modules": database.get("counts", {}).get("modules", 0),
                "events": database.get("counts", {}).get("events", 0),
                "audit_entries": database.get("counts", {}).get("audit_entries", 0),
            },
            "execution_enabled": False,
            "sandbox_verified": False,
            "notes": [
                "Inspection interface only; not a security certification.",
                (
                    "Database access uses SQLite read-only mode and never initializes "
                    "or migrates the store."
                ),
                (
                    "Execution controls remain disabled until an independently reviewed "
                    "sandbox is configured."
                ),
                (
                    "Component presence does not imply production readiness or successful "
                    "runtime tests."
                ),
            ],
        }

    def database_snapshot(
        self, *, event_limit: int = 50, tenant_id: str | None = None,
        tenant_scope: bool = False,
    ) -> dict[str, Any]:
        """Read kernel metadata without creating, migrating, or modifying its database."""
        path = self.database_path
        if not path.is_file():
            return {
                "available": False,
                "path": str(path),
                "reason": "database_file_not_found",
                "counts": {},
                "modules": [],
                "grants": [],
                "events": [],
                "audit": [],
                "config_keys": [],
                "executions": [],
            }

        try:
            uri = path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
                connection.row_factory = sqlite3.Row
                tables = {
                    row["name"]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }

                def rows(table: str, query: str, parameters: tuple = ()) -> list[dict]:
                    if table not in tables:
                        return []
                    return [
                        dict(row)
                        for row in connection.execute(query, parameters).fetchall()
                    ]

                modules = rows(
                    "kernel_modules",
                    "SELECT module_id, version, state, dependencies "
                    "FROM kernel_modules ORDER BY module_id",
                )
                for module in modules:
                    try:
                        module["dependencies"] = json.loads(module["dependencies"])
                    except (TypeError, ValueError):
                        module["dependencies"] = []
                grants = rows(
                    "kernel_grants",
                    "SELECT module_id, capability FROM kernel_grants "
                    "ORDER BY module_id, capability",
                )
                events = [] if tenant_scope else rows(
                    "kernel_events",
                    "SELECT event_id, event_name, payload, occurred_at FROM kernel_events "
                    "ORDER BY occurred_at DESC, event_id DESC LIMIT ?",
                    (event_limit,),
                )
                for event in events:
                    try:
                        event["payload"] = _redact_sensitive(json.loads(event["payload"]))
                    except (TypeError, ValueError):
                        event["payload"] = {"unreadable": True}
                audit_columns = (
                    {row["name"] for row in connection.execute(
                        "PRAGMA table_info(kernel_audit_log)"
                    ).fetchall()} if "kernel_audit_log" in tables else set()
                )
                if tenant_scope:
                    audit = []
                    if tenant_id and "tenant_id" in audit_columns:
                        audit = rows(
                            "kernel_audit_log",
                            "SELECT audit_seq,event_id,actor_id,action,payload,occurred_at,"
                            "previous_hash,entry_hash FROM kernel_audit_log "
                            "WHERE tenant_id=? ORDER BY audit_seq DESC LIMIT ?",
                            (tenant_id, event_limit),
                        )
                    elif tenant_id and "payload" in audit_columns:
                        try:
                            audit = rows(
                                "kernel_audit_log",
                                "SELECT audit_seq,event_id,actor_id,action,payload,occurred_at,"
                                "previous_hash,entry_hash FROM kernel_audit_log "
                                "WHERE json_valid(payload) AND json_extract(payload,'$.tenant_id')=? "
                                "ORDER BY audit_seq DESC LIMIT ?",
                                (tenant_id, event_limit),
                            )
                        except sqlite3.Error:
                            audit = []
                else:
                    audit = rows(
                        "kernel_audit_log",
                        "SELECT audit_seq, event_id, actor_id, action, payload, occurred_at, "
                        "previous_hash, entry_hash FROM kernel_audit_log "
                        "ORDER BY audit_seq DESC LIMIT ?",
                        (event_limit,),
                    )
                for entry in audit:
                    try:
                        entry["payload"] = _redact_sensitive(json.loads(entry["payload"]))
                    except (TypeError, ValueError):
                        entry["payload"] = {"unreadable": True}
                execution_columns = (
                    {
                        row["name"] for row in connection.execute(
                            "PRAGMA table_info(kernel_executions)"
                        ).fetchall()
                    } if "kernel_executions" in tables else set()
                )
                execution_fields = [
                    "execution_id", "module_id", "status", "created_at", "updated_at"
                ]
                for field, fallback in (
                    ("priority", "0 AS priority"),
                    ("heartbeat_at", "NULL AS heartbeat_at"),
                    ("lease_expires_at", "NULL AS lease_expires_at"),
                    ("error_code", "NULL AS error_code"),
                ):
                    execution_fields.append(field if field in execution_columns else fallback)
                if tenant_scope:
                    executions = rows(
                        "kernel_executions",
                        "SELECT " + ", ".join(execution_fields)
                        + " FROM kernel_executions WHERE tenant_id=? "
                        "ORDER BY created_at DESC LIMIT ?",
                        (tenant_id, event_limit),
                    ) if tenant_id and "tenant_id" in execution_columns else []
                else:
                    executions = rows(
                        "kernel_executions",
                        "SELECT " + ", ".join(execution_fields)
                        + " FROM kernel_executions ORDER BY created_at DESC LIMIT ?",
                        (event_limit,),
                    )
                config_keys = rows(
                    "kernel_config",
                    "SELECT config_key, updated_at FROM kernel_config ORDER BY config_key",
                )

                counts = {
                    "modules": len(modules),
                    "grants": len(grants),
                    "events": len(events) if tenant_scope else (
                        int(connection.execute("SELECT COUNT(*) FROM kernel_events").fetchone()[0])
                        if "kernel_events" in tables else 0
                    ),
                    "audit_entries": len(audit) if tenant_scope else (
                        int(connection.execute("SELECT COUNT(*) FROM kernel_audit_log").fetchone()[0])
                        if "kernel_audit_log" in tables else 0
                    ),
                    "executions": len(executions) if tenant_scope else (
                        int(connection.execute("SELECT COUNT(*) FROM kernel_executions").fetchone()[0])
                        if "kernel_executions" in tables else 0
                    ),
                    "config_entries": len(config_keys),
                }
                integrity = str(connection.execute("PRAGMA quick_check").fetchone()[0])
                audit_integrity = (
                    {"available": False, "ok": False, "reason": "tenant_scoped_partial_chain"}
                    if tenant_scope else self._verify_audit(connection, tables)
                )
                return {
                    "available": True,
                    "path": str(path),
                    "tenant_scope": tenant_scope,
                    "tenant_id": tenant_id if tenant_scope else None,
                    "tables": sorted(tables),
                    "counts": counts,
                    "modules": modules,
                    "grants": grants,
                    "events": events,
                    "audit": audit,
                    "audit_integrity": audit_integrity,
                    "config_keys": config_keys,
                    "executions": executions,
                    "sqlite_integrity": integrity,
                }
        except (OSError, sqlite3.Error) as exc:
            return {
                "available": False,
                "path": str(path),
                "reason": type(exc).__name__,
                "counts": {},
                "modules": [],
                "grants": [],
                "events": [],
                "audit": [],
                "config_keys": [],
                "executions": [],
            }

    def tenant_resource_snapshot(
        self, resource: str, tenant_id: str, *, limit: int = 100
    ) -> dict[str, Any]:
        """Read only explicitly tenant-keyed worker or audit records; fail closed otherwise."""
        if resource not in {"workers", "audit"}:
            raise ValueError("unsupported tenant resource")
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("a valid tenant identifier is required")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        table = "kernel_executions" if resource == "workers" else "kernel_audit_log"
        path = self.database_path
        if not path.is_file():
            raise FileNotFoundError("kernel database is unavailable")
        uri = path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
            connection.row_factory = sqlite3.Row
            exists = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone()
            if exists is None:
                return {
                    "tenant_id": tenant_id, "resource": resource, "scope": "tenant",
                    "records": [], "count": 0,
                }
            columns = {
                row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()
            }
            use_payload_tenant = (
                resource == "audit" and "tenant_id" not in columns and "payload" in columns
            )
            if "tenant_id" not in columns and not use_payload_tenant:
                raise PermissionError("tenant isolation is not available for this kernel resource")
            allowed = (
                ("execution_id", "module_id", "status", "priority", "created_at",
                 "updated_at", "heartbeat_at", "lease_expires_at", "error_code")
                if resource == "workers"
                else ("audit_seq", "event_id", "tenant_id", "actor_id", "action", "payload",
                      "occurred_at", "previous_hash", "entry_hash")
            )
            selected = [field for field in allowed if field in columns]
            if not selected:
                return {"tenant_id": tenant_id, "resource": resource, "records": [], "count": 0}
            order = "created_at DESC" if resource == "workers" and "created_at" in columns else (
                "audit_seq DESC" if resource == "audit" and "audit_seq" in columns else selected[0]
            )
            scope_clause = (
                "json_valid(payload) AND json_extract(payload,'$.tenant_id')=?"
                if use_payload_tenant else "tenant_id=?"
            )
            try:
                rows = connection.execute(
                    "SELECT " + ", ".join(selected) + f" FROM {table} "
                    "WHERE " + scope_clause + " ORDER BY " + order + " LIMIT ?",
                    (tenant_id, limit),
                ).fetchall()
            except sqlite3.Error as exc:
                raise PermissionError("tenant audit filtering is not supported by this database") from exc
            records = [dict(row) for row in rows]
            for record in records:
                if "payload" in record:
                    try:
                        record["payload"] = _redact_sensitive(json.loads(record["payload"]))
                    except (TypeError, ValueError):
                        record["payload"] = {"unreadable": True}
            return {
                "tenant_id": tenant_id,
                "resource": resource,
                "scope": "tenant",
                "count": len(records),
                "records": records,
                "isolation": (
                    "enforced_by_hash_linked_audit_payload"
                    if resource == "audit" and use_payload_tenant
                    else "enforced_by_tenant_id_column"
                ),
            }

    @staticmethod
    def _verify_audit(
        connection: sqlite3.Connection, tables: set[str]
    ) -> dict[str, Any]:
        if "kernel_audit_log" not in tables:
            return {"available": False, "ok": False, "reason": "audit_table_missing"}
        rows = connection.execute(
            "SELECT audit_seq, event_id, actor_id, action, payload, occurred_at, "
            "previous_hash, entry_hash FROM kernel_audit_log ORDER BY audit_seq ASC"
        ).fetchall()
        expected_previous = "0" * 64
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except (TypeError, ValueError):
                return {
                    "available": True,
                    "ok": False,
                    "entries": len(rows),
                    "invalid_sequence": row["audit_seq"],
                }
            body = {
                "event_id": row["event_id"],
                "actor_id": row["actor_id"],
                "action": row["action"],
                "payload": payload,
                "occurred_at": row["occurred_at"],
                "previous_hash": row["previous_hash"],
            }
            canonical = json.dumps(
                body, sort_keys=True, separators=(",", ":"), default=str
            )
            calculated = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if (
                row["previous_hash"] != expected_previous
                or row["entry_hash"] != calculated
            ):
                return {
                    "available": True,
                    "ok": False,
                    "entries": len(rows),
                    "invalid_sequence": row["audit_seq"],
                }
            expected_previous = row["entry_hash"]
        return {
            "available": True,
            "ok": True,
            "entries": len(rows),
            "invalid_sequence": None,
        }
