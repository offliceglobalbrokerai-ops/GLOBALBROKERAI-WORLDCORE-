"""Local SQLite registry for IDE project metadata.

Project records do not create directories or execute project code. File-system
workspace operations are intentionally a separate, later capability.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class ProjectConflictError(ValueError):
    """Raised when a project name is already in use in the workspace."""


class ProjectStore:
    """Persist metadata for projects in a local WORLDCORE workspace."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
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
                """
                CREATE TABLE IF NOT EXISTS ide_projects (
                    project_id TEXT PRIMARY KEY,
                    workspace_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    language TEXT NOT NULL,
                    framework TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'planned'
                        CHECK(status IN ('planned', 'active', 'archived')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                )
                """
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_ide_projects_workspace_name "
                "ON ide_projects(workspace_id, name COLLATE NOCASE)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_ide_projects_workspace_updated "
                "ON ide_projects(workspace_id, updated_at DESC)"
            )

    @staticmethod
    def _validate_text(value: str, field: str, maximum: int, *, required: bool = True) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be text")
        normalized = value.strip()
        if required and not normalized:
            raise ValueError(f"{field} is required")
        if len(normalized) > maximum:
            raise ValueError(f"{field} must be at most {maximum} characters")
        return normalized

    def create_project(
        self,
        *,
        name: str,
        language: str,
        framework: str = "",
        description: str = "",
        workspace_id: str = "local",
    ) -> dict[str, Any]:
        project_name = self._validate_text(name, "name", 120)
        project_language = self._validate_text(language, "language", 80)
        project_framework = self._validate_text(framework, "framework", 80, required=False)
        project_description = self._validate_text(description, "description", 1000, required=False)
        workspace = self._validate_text(workspace_id, "workspace_id", 120)
        project_id = str(uuid4())
        with self._lock, self._connect() as connection:
            try:
                connection.execute(
                    """
                    INSERT INTO ide_projects(
                        project_id, workspace_id, name, description, language, framework
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (project_id, workspace, project_name, project_description,
                     project_language, project_framework),
                )
            except sqlite3.IntegrityError as exc:
                raise ProjectConflictError(
                    "A project with this name already exists in the workspace"
                ) from exc
            row = connection.execute(
                "SELECT * FROM ide_projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return dict(row)

    def list_projects(
        self, *, workspace_id: str = "local", limit: int = 100
    ) -> list[dict[str, Any]]:
        workspace = self._validate_text(workspace_id, "workspace_id", 120)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM ide_projects WHERE workspace_id = ?
                ORDER BY updated_at DESC, name COLLATE NOCASE LIMIT ?
                """,
                (workspace, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_project(
        self, project_id: str, *, workspace_id: str = "local"
    ) -> dict[str, Any] | None:
        project = self._validate_text(project_id, "project_id", 64)
        workspace = self._validate_text(workspace_id, "workspace_id", 120)
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM ide_projects WHERE project_id = ? AND workspace_id = ?",
                (project, workspace),
            ).fetchone()
        return dict(row) if row is not None else None
