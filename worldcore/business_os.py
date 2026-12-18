"""Tenant-scoped business workspace records for WORLD BUSINESS OS.

This is a metadata/workflow foundation, not a bookkeeping, payment, e-signature,
inventory valuation, or external automation engine. All access control is enforced
by the API through the existing organization membership service.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


RESOURCE_STATUSES: dict[str, frozenset[str]] = {
    "business_profiles": frozenset({"active", "inactive", "archived"}),
    "customers": frozenset({"active", "inactive", "archived"}),
    "contacts": frozenset({"active", "inactive", "archived"}),
    "leads": frozenset({"new", "qualified", "disqualified", "converted", "archived"}),
    "opportunities": frozenset({"open", "won", "lost", "on_hold", "archived"}),
    "projects": frozenset({"planned", "active", "on_hold", "completed", "archived"}),
    "tasks": frozenset({"todo", "in_progress", "blocked", "done", "cancelled", "archived"}),
    "calendar_events": frozenset({"scheduled", "completed", "cancelled", "archived"}),
    "products_services": frozenset({"draft", "active", "inactive", "archived"}),
    "quotes": frozenset({"draft", "sent", "accepted", "rejected", "expired", "archived"}),
    "orders": frozenset({"draft", "confirmed", "fulfilled", "cancelled", "archived"}),
    "invoices": frozenset({"draft", "issued", "paid", "overdue", "void", "archived"}),
    "expenses": frozenset({"draft", "submitted", "approved", "rejected", "paid", "archived"}),
    "budgets": frozenset({"draft", "active", "closed", "archived"}),
    "vendors": frozenset({"active", "inactive", "blocked", "archived"}),
    "purchase_orders": frozenset({"draft", "approved", "sent", "received", "cancelled", "archived"}),
    "inventory_items": frozenset({"active", "inactive", "archived"}),
    "documents": frozenset({"draft", "review", "approved", "archived"}),
    "contracts": frozenset({"draft", "review", "approved", "active", "expired", "terminated", "archived"}),
    "workflows": frozenset({"draft", "active", "paused", "archived"}),
}
DEFAULT_STATUS = {
    "leads": "new", "opportunities": "open", "projects": "planned",
    "tasks": "todo", "calendar_events": "scheduled", "products_services": "draft",
    "quotes": "draft", "orders": "draft", "invoices": "draft", "expenses": "draft",
    "budgets": "draft", "purchase_orders": "draft", "documents": "draft",
    "contracts": "draft", "workflows": "draft",
}
_FORBIDDEN_KEYS = frozenset({
    "password", "password_hash", "secret", "access_token", "refresh_token",
    "api_key", "private_key", "card_number", "cvv", "cvc",
})


def _reject_secrets(value: Any, depth: int = 0) -> None:
    if depth > 12:
        raise ValueError("Business data nesting exceeds the supported depth")
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).strip().casefold()
            if normalized in _FORBIDDEN_KEYS:
                raise ValueError("Credentials and payment-card data cannot be stored in business records")
            _reject_secrets(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 500:
            raise ValueError("Business data arrays are limited to 500 items")
        for item in value:
            _reject_secrets(item, depth + 1)


class BusinessOSStore:
    """SQLite repository for 20 organization-scoped business resource families."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw_path = str(database_path)
        self._lock = RLock()
        self._uri = raw_path == ":memory:"
        self.database_path = (
            "file:worldcore_business_os_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._uri else raw_path
        )
        self._keeper = sqlite3.connect(self.database_path, timeout=10, uri=True) if self._uri else None
        if not self._uri:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, uri=self._uri)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS business_records (
                    resource_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    data_json TEXT NOT NULL DEFAULT '{}',
                    version INTEGER NOT NULL DEFAULT 1 CHECK(version >= 1),
                    created_by TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_business_records_tenant_type_updated
                    ON business_records(tenant_id, resource_type, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_business_records_tenant_status
                    ON business_records(tenant_id, status);
                CREATE TABLE IF NOT EXISTS business_audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_business_audit_tenant_event
                    ON business_audit_events(tenant_id, event_id DESC);
            """)

    @staticmethod
    def resource_types() -> list[str]:
        return sorted(RESOURCE_STATUSES)

    @staticmethod
    def _validate_type(resource_type: str) -> str:
        value = resource_type.strip().lower()
        if value not in RESOURCE_STATUSES:
            raise ValueError("Unsupported business resource type")
        return value

    @staticmethod
    def _validate_data(data: dict[str, Any] | None) -> str:
        payload = data or {}
        if not isinstance(payload, dict):
            raise ValueError("Business data must be a JSON object")
        _reject_secrets(payload)
        try:
            encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("Business data must contain valid JSON values") from exc
        if len(encoded.encode("utf-8")) > 32_000:
            raise ValueError("Business data exceeds the 32 KB limit")
        return encoded

    @staticmethod
    def _record(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["data"] = json.loads(item.pop("data_json"))
        return item

    def create(
        self, *, tenant_id: str, resource_type: str, name: str, actor_id: str,
        description: str = "", status: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        kind = self._validate_type(resource_type)
        clean_name, clean_description = name.strip(), description.strip()
        if not clean_name or len(clean_name) > 200:
            raise ValueError("Name must contain 1 to 200 characters")
        if len(clean_description) > 5000:
            raise ValueError("Description must not exceed 5000 characters")
        if not tenant_id.strip() or not actor_id.strip():
            raise ValueError("Tenant and actor context are required")
        selected_status = (status or DEFAULT_STATUS.get(kind, "active")).strip().lower()
        if selected_status not in RESOURCE_STATUSES[kind]:
            raise ValueError("Invalid status for this business resource")
        encoded = self._validate_data(data)
        resource_id = str(uuid4())
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT INTO business_records
                   (resource_id, tenant_id, resource_type, name, description, status,
                    data_json, created_by, updated_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (resource_id, tenant_id, kind, clean_name, clean_description,
                 selected_status, encoded, actor_id, actor_id),
            )
            connection.execute(
                """INSERT INTO business_audit_events
                   (tenant_id, resource_id, resource_type, actor_id, action, version)
                   VALUES (?, ?, ?, ?, 'created', 1)""",
                (tenant_id, resource_id, kind, actor_id),
            )
            row = connection.execute(
                "SELECT * FROM business_records WHERE resource_id=? AND tenant_id=?",
                (resource_id, tenant_id),
            ).fetchone()
        return self._record(row) or {}

    def list(
        self, *, tenant_id: str, resource_type: str, limit: int = 50,
        offset: int = 0, status: str | None = None, query: str = "",
    ) -> list[dict[str, Any]]:
        kind = self._validate_type(resource_type)
        if not 1 <= limit <= 100 or not 0 <= offset <= 100_000:
            raise ValueError("Invalid pagination bounds")
        if status is not None and status not in RESOURCE_STATUSES[kind]:
            raise ValueError("Invalid status for this business resource")
        sql = "SELECT * FROM business_records WHERE tenant_id=? AND resource_type=?"
        params: list[Any] = [tenant_id, kind]
        if status:
            sql += " AND status=?"
            params.append(status)
        clean_query = query.strip()
        if clean_query:
            if len(clean_query) > 120:
                raise ValueError("Search query must not exceed 120 characters")
            sql += " AND (name LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\')"
            escaped = clean_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params.extend([f"%{escaped}%", f"%{escaped}%"])
        sql += " ORDER BY updated_at DESC, resource_id LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._lock, self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [self._record(row) or {} for row in rows]

    def get(self, *, tenant_id: str, resource_type: str, resource_id: str) -> dict[str, Any] | None:
        kind = self._validate_type(resource_type)
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT * FROM business_records
                   WHERE tenant_id=? AND resource_type=? AND resource_id=?""",
                (tenant_id, kind, resource_id),
            ).fetchone()
        return self._record(row)

    def update(
        self, *, tenant_id: str, resource_type: str, resource_id: str,
        actor_id: str, expected_version: int, name: str | None = None,
        description: str | None = None, status: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        kind = self._validate_type(resource_type)
        if expected_version < 1:
            raise ValueError("Expected version must be positive")
        if name is None and description is None and status is None and data is None:
            raise ValueError("At least one field must be updated")
        assignments: list[str] = []
        values: list[Any] = []
        if name is not None:
            clean = name.strip()
            if not clean or len(clean) > 200:
                raise ValueError("Name must contain 1 to 200 characters")
            assignments.append("name=?")
            values.append(clean)
        if description is not None:
            clean = description.strip()
            if len(clean) > 5000:
                raise ValueError("Description must not exceed 5000 characters")
            assignments.append("description=?")
            values.append(clean)
        if status is not None:
            clean_status = status.strip().lower()
            if clean_status not in RESOURCE_STATUSES[kind]:
                raise ValueError("Invalid status for this business resource")
            assignments.append("status=?")
            values.append(clean_status)
        if data is not None:
            assignments.append("data_json=?")
            values.append(self._validate_data(data))
        assignments.extend(["version=version+1", "updated_by=?", "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')"])
        values.extend([actor_id, tenant_id, kind, resource_id, expected_version])
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            cursor = connection.execute(
                f"""UPDATE business_records SET {", ".join(assignments)}
                    WHERE tenant_id=? AND resource_type=? AND resource_id=? AND version=?""",
                values,
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM business_records WHERE tenant_id=? AND resource_type=? AND resource_id=?",
                (tenant_id, kind, resource_id),
            ).fetchone()
            version = int(row["version"])
            connection.execute(
                """INSERT INTO business_audit_events
                   (tenant_id, resource_id, resource_type, actor_id, action, version)
                   VALUES (?, ?, ?, ?, 'updated', ?)""",
                (tenant_id, resource_id, kind, actor_id, version),
            )
        return self._record(row)

    def archive(
        self, *, tenant_id: str, resource_type: str, resource_id: str,
        actor_id: str, expected_version: int,
    ) -> dict[str, Any] | None:
        return self.update(
            tenant_id=tenant_id, resource_type=resource_type, resource_id=resource_id,
            actor_id=actor_id, expected_version=expected_version, status="archived",
        )

    def audit_history(self, *, tenant_id: str, resource_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Invalid audit limit")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT event_id, tenant_id, resource_id, resource_type, actor_id,
                          action, version, created_at
                   FROM business_audit_events
                   WHERE tenant_id=? AND resource_id=?
                   ORDER BY event_id DESC LIMIT ?""",
                (tenant_id, resource_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]
