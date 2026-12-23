"""Account-owned consent records for AI PERSONAL X integrations.

This store records granted capability scopes only. It never stores OAuth tokens,
provider credentials, or claims that a provider account is connected.
"""
from __future__ import annotations

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Iterator

from worldcore.personal.catalog import get_provider


class PersonalConsentStore:
    """Persist per-account integration scopes with strict provider allowlisting."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.database_path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def _initialize(self) -> None:
        with self._lock, self._connection() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS personal_integration_scopes (
                    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    provider_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    granted_at TEXT NOT NULL DEFAULT (
                        strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    ),
                    PRIMARY KEY (user_id, provider_id, scope)
                )
                """
            )
            db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_personal_scopes_user
                ON personal_integration_scopes(user_id, provider_id)
                """
            )

    @staticmethod
    def _validate_user_id(user_id: str) -> None:
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 200:
            raise ValueError("A valid account user_id is required.")

    def grant_scopes(
        self, user_id: str, provider_id: str, scopes: tuple[str, ...] | list[str]
    ) -> tuple[str, ...]:
        """Grant only capabilities declared by the selected provider manifest."""
        self._validate_user_id(user_id)
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("A provider_id is required.")
        try:
            provider = get_provider(provider_id)
        except KeyError as exc:
            raise ValueError("Unknown integration provider.") from exc
        if not isinstance(scopes, (tuple, list)) or not scopes:
            raise ValueError("At least one capability scope must be selected.")
        if any(not isinstance(scope, str) or not scope.strip() for scope in scopes):
            raise ValueError("Capability scopes must be non-empty strings.")
        if len(set(scopes)) != len(scopes):
            raise ValueError("Duplicate capability scopes are not allowed.")
        allowed = set(provider.capabilities)
        requested = set(scopes)
        if not requested.issubset(allowed):
            raise ValueError("Requested scope is not declared by this provider.")
        with self._lock, self._connection() as db:
            db.executemany(
                """
                INSERT INTO personal_integration_scopes(user_id, provider_id, scope)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, provider_id, scope)
                DO UPDATE SET granted_at = excluded.granted_at
                """,
                [(user_id, provider_id, scope) for scope in sorted(requested)],
            )
        return tuple(sorted(requested))

    def revoke_provider(self, user_id: str, provider_id: str) -> int:
        """Revoke every stored scope for one provider and one account."""
        self._validate_user_id(user_id)
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("A provider_id is required.")
        with self._lock, self._connection() as db:
            cursor = db.execute(
                """
                DELETE FROM personal_integration_scopes
                WHERE user_id = ? AND provider_id = ?
                """,
                (user_id, provider_id),
            )
            return int(cursor.rowcount)

    def list_grants(self, user_id: str) -> dict[str, tuple[str, ...]]:
        """Return provider scopes belonging only to the requested account."""
        self._validate_user_id(user_id)
        with self._lock, self._connection() as db:
            rows = db.execute(
                """
                SELECT provider_id, scope
                FROM personal_integration_scopes
                WHERE user_id = ?
                ORDER BY provider_id, scope
                """,
                (user_id,),
            ).fetchall()
        grants: dict[str, list[str]] = {}
        for row in rows:
            grants.setdefault(str(row["provider_id"]), []).append(str(row["scope"]))
        return {provider_id: tuple(scopes) for provider_id, scopes in grants.items()}

    def scopes_for_user(self, user_id: str) -> frozenset[str]:
        """Return the union of explicitly granted scopes for an authenticated account."""
        return frozenset(
            scope
            for scopes in self.list_grants(user_id).values()
            for scope in scopes
        )


__all__ = ["PersonalConsentStore"]
