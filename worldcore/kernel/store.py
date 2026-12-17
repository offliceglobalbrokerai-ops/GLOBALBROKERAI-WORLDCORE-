"""SQLite persistence for kernel module metadata and explicit grants."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any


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
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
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
