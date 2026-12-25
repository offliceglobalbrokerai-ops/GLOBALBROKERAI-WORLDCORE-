"""Persistent registry for AI Orchestrator subfunctions.

The registry stores implementation evidence and lifecycle metadata; registering a
catalogue entry never implies that its capability is implemented or executable.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


VALID_STATES = {"planned", "in_progress", "implemented", "verified", "blocked"}


@dataclass(frozen=True)
class SubfunctionDefinition:
    subfunction_id: str
    area_id: str
    name: str
    description: str = ""
    dependencies: tuple[str, ...] = ()
    required_permissions: tuple[str, ...] = ()


class SubfunctionRegistry:
    """SQLite-backed catalogue and evidence ledger for OMEGA governance."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS ai_subfunctions (
                    subfunction_id TEXT PRIMARY KEY,
                    area_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    dependencies_json TEXT NOT NULL DEFAULT '[]',
                    permissions_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'planned'
                        CHECK(status IN ('planned','in_progress','implemented','verified','blocked')),
                    implementation_ref TEXT,
                    test_ref TEXT,
                    version INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS ai_subfunction_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    subfunction_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    FOREIGN KEY(subfunction_id) REFERENCES ai_subfunctions(subfunction_id)
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_ai_subfunctions_area ON ai_subfunctions(area_id, subfunction_id)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_ai_subfunctions_status ON ai_subfunctions(status)")

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, object]:
        item = dict(row)
        item["dependencies"] = json.loads(item.pop("dependencies_json"))
        item["required_permissions"] = json.loads(item.pop("permissions_json"))
        return item

    def register_catalogue(self, definitions: Iterable[SubfunctionDefinition]) -> int:
        """Idempotently register definitions; never overwrite existing lifecycle evidence."""
        items = list(definitions)
        ids = [item.subfunction_id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate subfunction IDs in catalogue")
        known = set(ids)
        for item in items:
            if not item.subfunction_id or not item.area_id or not item.name.strip():
                raise ValueError("Subfunction ID, area ID and name are required")
            missing = set(item.dependencies) - known
            if missing:
                raise ValueError(f"Unknown dependencies for {item.subfunction_id}: {sorted(missing)}")
            if item.subfunction_id in item.dependencies:
                raise ValueError("A subfunction cannot depend on itself")
        with self._connect() as db:
            for item in items:
                db.execute("""
                    INSERT OR IGNORE INTO ai_subfunctions
                    (subfunction_id, area_id, name, description, dependencies_json, permissions_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    item.subfunction_id, item.area_id, item.name, item.description,
                    json.dumps(item.dependencies), json.dumps(item.required_permissions),
                ))
        return len(items)

    def get(self, subfunction_id: str) -> dict[str, object] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM ai_subfunctions WHERE subfunction_id = ?", (subfunction_id,)
            ).fetchone()
        return self._serialize(row) if row else None

    def list(
        self, *, area_id: str | None = None, status: str | None = None,
        limit: int = 100, offset: int = 0,
    ) -> list[dict[str, object]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset must be non-negative")
        clauses: list[str] = []
        params: list[object] = []
        if area_id:
            clauses.append("area_id = ?")
            params.append(area_id)
        if status:
            if status not in VALID_STATES:
                raise ValueError("Unknown subfunction status")
            clauses.append("status = ?")
            params.append(status)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        params.extend([limit, offset])
        with self._connect() as db:
            rows = db.execute(
                f"SELECT * FROM ai_subfunctions{where} ORDER BY subfunction_id LIMIT ? OFFSET ?",
                params,
            ).fetchall()
        return [self._serialize(row) for row in rows]

    def set_status(
        self, subfunction_id: str, status: str, *, actor_id: str,
        implementation_ref: str | None = None, test_ref: str | None = None,
        details: dict[str, object] | None = None,
    ) -> dict[str, object] | None:
        if status not in VALID_STATES:
            raise ValueError("Unknown subfunction status")
        if not actor_id.strip():
            raise ValueError("actor_id is required")
        if status in {"implemented", "verified"} and not implementation_ref:
            raise ValueError("Implementation reference is required")
        if status == "verified" and not test_ref:
            raise ValueError("Test evidence reference is required for verified status")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM ai_subfunctions WHERE subfunction_id = ?", (subfunction_id,)
            ).fetchone()
            if row is None:
                return None
            if status == "verified":
                dependencies = json.loads(row["dependencies_json"])
                if dependencies:
                    placeholders = ",".join("?" for _ in dependencies)
                    verified = {
                        r["subfunction_id"] for r in db.execute(
                            f"SELECT subfunction_id FROM ai_subfunctions WHERE status = 'verified' AND subfunction_id IN ({placeholders})",
                            dependencies,
                        ).fetchall()
                    }
                    if verified != set(dependencies):
                        raise ValueError("All dependencies must be verified first")
            db.execute("""
                UPDATE ai_subfunctions SET status = ?, implementation_ref = ?,
                    test_ref = ?, version = version + 1, updated_by = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE subfunction_id = ?
            """, (status, implementation_ref, test_ref, actor_id, subfunction_id))
            db.execute("""
                INSERT INTO ai_subfunction_audit(subfunction_id, action, actor_id, details_json)
                VALUES (?, ?, ?, ?)
            """, (subfunction_id, f"status:{status}", actor_id, json.dumps(details or {})))
            updated = db.execute(
                "SELECT * FROM ai_subfunctions WHERE subfunction_id = ?", (subfunction_id,)
            ).fetchone()
        return self._serialize(updated)

    def summary(self) -> dict[str, object]:
        with self._connect() as db:
            total = db.execute("SELECT COUNT(*) FROM ai_subfunctions").fetchone()[0]
            by_status = {
                row["status"]: row["count"] for row in db.execute(
                    "SELECT status, COUNT(*) AS count FROM ai_subfunctions GROUP BY status"
                )
            }
            areas = db.execute(
                "SELECT COUNT(DISTINCT area_id) FROM ai_subfunctions"
            ).fetchone()[0]
        return {"total": total, "areas": areas, "by_status": by_status}

    def audit(self, subfunction_id: str, *, limit: int = 100) -> list[dict[str, object]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be 1..500")
        with self._connect() as db:
            rows = db.execute("""
                SELECT * FROM ai_subfunction_audit WHERE subfunction_id = ?
                ORDER BY event_id DESC LIMIT ?
            """, (subfunction_id, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("details_json"))
            result.append(item)
        return result
