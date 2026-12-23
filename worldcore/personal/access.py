"""Per-account integration consent and one-time assistant action confirmations.

This store contains consent metadata only. OAuth credentials and provider tokens
are intentionally not stored here.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from worldcore.schema_migrations import run_migrations


class PersonalIntegrationStore:
    """Persist user-owned scopes and expiring, one-time action confirmations."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        run_migrations(self.database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def get_grant(self, user_id: str, provider_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT provider_id,scopes_json,consented_at,revoked_at "
                "FROM personal_integration_grants WHERE user_id=? AND provider_id=?",
                (user_id, provider_id),
            ).fetchone()
        if row is None or row["revoked_at"] is not None:
            return None
        result = dict(row)
        result["scopes"] = json.loads(result.pop("scopes_json"))
        return result

    def scopes(self, user_id: str) -> frozenset[str]:
        with self._connect() as db:
            current = int(time.time())
            db.execute(
                "DELETE FROM personal_action_confirmations WHERE expires_at<=? "
                "OR (consumed_at IS NOT NULL AND consumed_at<?)",
                (current, current - 86400),
            )
            rows = db.execute(
                "SELECT scopes_json FROM personal_integration_grants "
                "WHERE user_id=? AND revoked_at IS NULL",
                (user_id,),
            ).fetchall()
        granted: set[str] = set()
        for row in rows:
            values = json.loads(row["scopes_json"])
            if isinstance(values, list):
                granted.update(value for value in values if isinstance(value, str))
        return frozenset(granted)

    def grant(
        self, user_id: str, provider_id: str, scopes: list[str], *, now: int | None = None
    ) -> dict[str, Any]:
        if not user_id.strip() or not provider_id.strip():
            raise ValueError("User and provider identities are required")
        if not scopes or any(not isinstance(scope, str) or not scope.strip() for scope in scopes):
            raise ValueError("At least one valid integration scope is required")
        normalized = sorted(set(scopes))
        timestamp = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                INSERT INTO personal_integration_grants(
                    user_id,provider_id,scopes_json,consented_at,revoked_at
                ) VALUES(?,?,?,?,NULL)
                ON CONFLICT(user_id,provider_id) DO UPDATE SET
                    scopes_json=excluded.scopes_json,
                    consented_at=excluded.consented_at,
                    revoked_at=NULL
            """, (user_id, provider_id, json.dumps(normalized), timestamp))
        return self.get_grant(user_id, provider_id) or {}

    def revoke(self, user_id: str, provider_id: str, *, now: int | None = None) -> bool:
        timestamp = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "UPDATE personal_integration_grants SET revoked_at=? "
                "WHERE user_id=? AND provider_id=? AND revoked_at IS NULL",
                (timestamp, user_id, provider_id),
            )
            db.execute(
                "UPDATE personal_action_confirmations SET consumed_at=?,command_text='',plan_json='{}' "
                "WHERE user_id=? AND provider_id=? AND consumed_at IS NULL",
                (timestamp, user_id, provider_id),
            )
        return cur.rowcount == 1

    def create_confirmation(
        self,
        user_id: str,
        provider_id: str,
        command_text: str,
        plan: dict[str, Any],
        *,
        now: int | None = None,
        lifetime_seconds: int = 300,
    ) -> tuple[str, int]:
        current = int(time.time()) if now is None else int(now)
        if lifetime_seconds < 30 or lifetime_seconds > 600:
            raise ValueError("Confirmation lifetime must be between 30 and 600 seconds")
        confirmation_id = secrets.token_urlsafe(32)
        command_hash = hashlib.sha256(command_text.encode("utf-8")).hexdigest()
        expires_at = current + lifetime_seconds
        with self._connect() as db:
            db.execute(
                "DELETE FROM personal_action_confirmations WHERE expires_at<=? "
                "OR (consumed_at IS NOT NULL AND consumed_at<?)",
                (current, current - 86400),
            )
            db.execute(
                "INSERT INTO personal_action_confirmations("
                "confirmation_id,user_id,provider_id,command_text,command_hash,plan_json,expires_at"
                ") VALUES(?,?,?,?,?,?,?)",
                (
                    confirmation_id, user_id, provider_id, command_text,
                    command_hash, json.dumps(plan, sort_keys=True), expires_at,
                ),
            )
        return confirmation_id, expires_at

    def consume_confirmation(
        self, user_id: str, confirmation_id: str, *, now: int | None = None
    ) -> dict[str, Any] | None:
        current = int(time.time()) if now is None else int(now)
        if not isinstance(confirmation_id, str) or not confirmation_id:
            return None
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM personal_action_confirmations "
                "WHERE confirmation_id=? AND user_id=? AND consumed_at IS NULL "
                "AND expires_at>?",
                (confirmation_id, user_id, current),
            ).fetchone()
            if row is None:
                return None
            cur = db.execute(
                "UPDATE personal_action_confirmations SET consumed_at=?,command_text='',plan_json='{}' "
                "WHERE confirmation_id=? AND user_id=? AND consumed_at IS NULL",
                (current, confirmation_id, user_id),
            )
            if cur.rowcount != 1:
                return None
            command_text = str(row["command_text"])
            expected_hash = hashlib.sha256(command_text.encode("utf-8")).hexdigest()
            if not secrets.compare_digest(expected_hash, str(row["command_hash"])):
                return None
            return {
                "provider_id": row["provider_id"],
                "command_text": command_text,
                "plan": json.loads(row["plan_json"]),
                "expires_at": row["expires_at"],
            }
