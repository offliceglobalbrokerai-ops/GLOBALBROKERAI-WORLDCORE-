"""Versioned, checksum-verified SQLite schema migration governance."""
from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

_MIGRATION_ID = re.compile(r"^[0-9]{4,6}_[a-z][a-z0-9_]{1,63}$")


class MigrationError(RuntimeError):
    """Base error for migration governance."""


class MigrationDriftError(MigrationError):
    """An already-applied migration differs from its recorded checksum."""


@dataclass(frozen=True)
class Migration:
    migration_id: str
    sql: str

    def __post_init__(self) -> None:
        if not isinstance(self.migration_id, str) or not _MIGRATION_ID.fullmatch(self.migration_id):
            raise ValueError("migration_id must be NNNN_name using lowercase letters and digits")
        if not isinstance(self.sql, str) or not self.sql.strip():
            raise ValueError("migration SQL must be a non-empty string")

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def _statements(script: str) -> list[str]:
    """Split SQL without breaking quoted semicolons or trigger bodies."""
    statements: list[str] = []
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            statement = buffer.strip()
            if statement:
                statements.append(statement)
            buffer = ""
    if buffer.strip():
        raise ValueError("migration SQL contains an incomplete statement")
    return statements


class SQLiteMigrationRunner:
    """Apply and inspect an ordered, immutable set of SQLite migrations."""

    def __init__(self, database_path: str | Path, *, timeout: float = 10.0) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ValueError("migration governance requires a persistent file-backed database")
        self.timeout = float(timeout)
        if self.database_path != ":memory:":
            path = Path(self.database_path).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path, timeout=self.timeout, isolation_level=None
        )
        connection.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @staticmethod
    def _normalize(migrations: Iterable[Migration]) -> list[Migration]:
        items = list(migrations)
        if any(not isinstance(item, Migration) for item in items):
            raise TypeError("all migrations must be Migration instances")
        ids = [item.migration_id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("migration IDs must be unique")
        return sorted(items, key=lambda item: item.migration_id)

    def status(self, migrations: Iterable[Migration]) -> dict[str, object]:
        items = self._normalize(migrations)
        with closing(self._connect()) as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS worldcore_schema_migrations (
                    migration_id TEXT PRIMARY KEY,
                    checksum TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )"""
            )
            rows = connection.execute(
                "SELECT migration_id, checksum, applied_at "
                "FROM worldcore_schema_migrations ORDER BY migration_id"
            ).fetchall()
        applied = {row[0]: {"checksum": row[1], "applied_at": row[2]} for row in rows}
        known = {item.migration_id: item for item in items}
        drift = sorted(
            migration_id for migration_id, record in applied.items()
            if migration_id in known and record["checksum"] != known[migration_id].checksum
        )
        unknown = sorted(set(applied) - set(known))
        pending = sorted(set(known) - set(applied))
        return {
            "applied": sorted(applied),
            "pending": pending,
            "unknown_applied": unknown,
            "checksum_drift": drift,
            "current_version": max(applied, default=None),
            "target_version": max(known, default=None),
            "healthy": not drift and not unknown,
        }

    def apply(self, migrations: Iterable[Migration]) -> dict[str, object]:
        items = self._normalize(migrations)
        applied_now: list[str] = []
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """CREATE TABLE IF NOT EXISTS worldcore_schema_migrations (
                        migration_id TEXT PRIMARY KEY,
                        checksum TEXT NOT NULL,
                        applied_at TEXT NOT NULL
                    )"""
                )
                rows = connection.execute(
                    "SELECT migration_id, checksum FROM worldcore_schema_migrations"
                ).fetchall()
                applied = {row[0]: row[1] for row in rows}
                known = {item.migration_id: item for item in items}
                unknown = sorted(set(applied) - set(known))
                if unknown:
                    raise MigrationError(
                        "database contains migrations absent from this manifest"
                    )
                for migration in items:
                    previous = applied.get(migration.migration_id)
                    if previous is not None:
                        if previous != migration.checksum:
                            raise MigrationDriftError(
                                "applied migration checksum changed: "
                                f"{migration.migration_id}"
                            )
                        continue
                    for statement in _statements(migration.sql):
                        connection.execute(statement)
                    connection.execute(
                        """INSERT INTO worldcore_schema_migrations
                           (migration_id, checksum, applied_at) VALUES (?, ?, ?)""",
                        (
                            migration.migration_id,
                            migration.checksum,
                            datetime.now(timezone.utc).isoformat(),
                        ),
                    )
                    applied_now.append(migration.migration_id)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return {
            "applied_now": applied_now,
            "current_version": max([*applied, *applied_now], default=None),
            "healthy": True,
        }
