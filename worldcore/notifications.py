"""Tenant-scoped in-app notification inbox.

This module stores notifications for authenticated application services. It does not send
email, SMS, push messages, or call external providers. Callers must derive tenant_id and
user_id from the authenticated request context, never from untrusted payload fields.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class NotificationStore:
    """Durable SQLite inbox with tenant isolation and idempotent creation."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        raw_path = str(database_path)
        self._lock = RLock()
        self._uri = raw_path == ":memory:"
        self.database_path = (
            "file:worldcore_notifications_" + uuid4().hex + "?mode=memory&cache=shared"
            if self._uri else raw_path
        )
        self._keeper = (
            sqlite3.connect(self.database_path, timeout=10, uri=True)
            if self._uri else None
        )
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
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS worldcore_notifications (
                    notification_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    idempotency_key TEXT,
                    created_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    read_at TEXT,
                    UNIQUE(tenant_id, user_id, idempotency_key)
                );
                CREATE INDEX IF NOT EXISTS idx_worldcore_notifications_inbox
                    ON worldcore_notifications(tenant_id, user_id, read_at, created_at);
                CREATE INDEX IF NOT EXISTS idx_worldcore_notifications_type
                    ON worldcore_notifications(tenant_id, event_type, created_at);
                CREATE TABLE IF NOT EXISTS worldcore_notification_preferences (
                    tenant_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    in_app_enabled INTEGER NOT NULL DEFAULT 1
                        CHECK(in_app_enabled IN (0, 1)),
                    updated_at TEXT NOT NULL DEFAULT
                        (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    PRIMARY KEY(tenant_id, user_id)
                );
                """
            )

    @staticmethod
    def _identity(value: str, field: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a string")
        result = value.strip()
        if not result or len(result) > 200:
            raise ValueError(f"{field} must contain 1 to 200 characters")
        return result

    @staticmethod
    def _payload_json(payload: dict[str, Any] | None) -> str:
        value = {} if payload is None else payload
        if not isinstance(value, dict):
            raise ValueError("payload must be a JSON object")
        try:
            encoded = json.dumps(
                value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain finite JSON-compatible values") from exc
        if len(encoded.encode("utf-8")) > 16_384:
            raise ValueError("payload must not exceed 16384 UTF-8 bytes")
        return encoded

    def create(
        self,
        *,
        tenant_id: str,
        user_id: str,
        event_type: str,
        title: str,
        body: str = "",
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any] | None:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        kind = self._identity(event_type, "event_type")
        heading = self._identity(title, "title")
        if len(kind) > 120 or len(heading) > 200:
            raise ValueError("event_type must be <=120 and title <=200 characters")
        if not isinstance(body, str) or len(body) > 4000:
            raise ValueError("body must be a string of at most 4000 characters")
        key = self._identity(idempotency_key, "idempotency_key") if idempotency_key is not None else None
        if key is not None and len(key) > 200:
            raise ValueError("idempotency_key must be at most 200 characters")
        encoded_payload = self._payload_json(payload)

        with self._lock, self._connect() as connection:
            preference = connection.execute(
                """SELECT in_app_enabled FROM worldcore_notification_preferences
                   WHERE tenant_id = ? AND user_id = ?""",
                (tenant, user),
            ).fetchone()
            if preference is not None and not preference["in_app_enabled"]:
                return None
            if key is not None:
                existing = connection.execute(
                    """SELECT * FROM worldcore_notifications
                       WHERE tenant_id = ? AND user_id = ? AND idempotency_key = ?""",
                    (tenant, user, key),
                ).fetchone()
                if existing is not None:
                    if (
                        existing["event_type"] != kind
                        or existing["title"] != heading
                        or existing["body"] != body
                        or existing["payload_json"] != encoded_payload
                    ):
                        raise ValueError("idempotency_key was already used with different content")
                    return self._row(existing)
            notification_id = str(uuid4())
            connection.execute(
                """INSERT INTO worldcore_notifications
                   (notification_id, tenant_id, user_id, event_type, title, body,
                    payload_json, idempotency_key)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (notification_id, tenant, user, kind, heading, body, encoded_payload, key),
            )
            row = connection.execute(
                "SELECT * FROM worldcore_notifications WHERE notification_id = ?",
                (notification_id,),
            ).fetchone()
        return self._row(row) if row else None

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        result["is_read"] = result["read_at"] is not None
        return result

    def list_for_user(
        self, *, tenant_id: str, user_id: str, unread_only: bool = False, limit: int = 50
    ) -> list[dict[str, Any]]:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        query = """SELECT * FROM worldcore_notifications
                   WHERE tenant_id = ? AND user_id = ?"""
        parameters: list[Any] = [tenant, user]
        if unread_only:
            query += " AND read_at IS NULL"
        query += " ORDER BY created_at DESC, notification_id DESC LIMIT ?"
        parameters.append(limit)
        with self._lock, self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._row(row) for row in rows]

    def mark_read(
        self, notification_id: str, *, tenant_id: str, user_id: str
    ) -> dict[str, Any] | None:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        with self._lock, self._connect() as connection:
            connection.execute(
                """UPDATE worldcore_notifications
                   SET read_at = COALESCE(read_at, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                   WHERE notification_id = ? AND tenant_id = ? AND user_id = ?""",
                (notification_id, tenant, user),
            )
            row = connection.execute(
                """SELECT * FROM worldcore_notifications
                   WHERE notification_id = ? AND tenant_id = ? AND user_id = ?""",
                (notification_id, tenant, user),
            ).fetchone()
        return self._row(row) if row else None

    def mark_all_read(self, *, tenant_id: str, user_id: str) -> int:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE worldcore_notifications
                   SET read_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                   WHERE tenant_id = ? AND user_id = ? AND read_at IS NULL""",
                (tenant, user),
            )
        return cursor.rowcount

    def delete(
        self, notification_id: str, *, tenant_id: str, user_id: str
    ) -> bool:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """DELETE FROM worldcore_notifications
                   WHERE notification_id = ? AND tenant_id = ? AND user_id = ?""",
                (notification_id, tenant, user),
            )
        return cursor.rowcount == 1

    def get_preferences(self, *, tenant_id: str, user_id: str) -> dict[str, Any]:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT * FROM worldcore_notification_preferences
                   WHERE tenant_id = ? AND user_id = ?""",
                (tenant, user),
            ).fetchone()
        if row is None:
            return {"tenant_id": tenant, "user_id": user, "in_app_enabled": True}
        result = dict(row)
        result["in_app_enabled"] = bool(result["in_app_enabled"])
        return result

    def set_preferences(
        self, *, tenant_id: str, user_id: str, in_app_enabled: bool
    ) -> dict[str, Any]:
        tenant = self._identity(tenant_id, "tenant_id")
        user = self._identity(user_id, "user_id")
        if not isinstance(in_app_enabled, bool):
            raise ValueError("in_app_enabled must be a boolean")
        with self._lock, self._connect() as connection:
            connection.execute(
                """INSERT INTO worldcore_notification_preferences
                   (tenant_id, user_id, in_app_enabled)
                   VALUES (?, ?, ?)
                   ON CONFLICT(tenant_id, user_id) DO UPDATE SET
                     in_app_enabled = excluded.in_app_enabled,
                     updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')""",
                (tenant, user, int(in_app_enabled)),
            )
        return self.get_preferences(tenant_id=tenant, user_id=user)
