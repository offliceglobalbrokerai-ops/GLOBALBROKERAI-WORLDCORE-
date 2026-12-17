"""Consent-gated CSV ingestion and export for WORLDCORE intelligence records.

This module deliberately supports local CSV content only; it performs no network access.
"""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, UTC
from pathlib import Path
from typing import Any
from uuid import uuid4

from worldcore.intelligence import IntelligenceStore


MAX_CSV_BYTES = 1_000_000
MAX_CSV_ROWS = 1_000


class IntelligenceIO:
    """Local source registry and bounded CSV import/export."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS intelligence_sources (
                    source_id TEXT PRIMARY KEY, name TEXT NOT NULL, source_type TEXT NOT NULL,
                    consent_confirmed INTEGER NOT NULL, created_at TEXT NOT NULL,
                    last_import_at TEXT, imported_records INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS intelligence_imports (
                    import_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, row_count INTEGER NOT NULL,
                    imported_at TEXT NOT NULL, status TEXT NOT NULL,
                    FOREIGN KEY(source_id) REFERENCES intelligence_sources(source_id)
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def import_csv(
        self, store: IntelligenceStore, *, source_id: str, csv_text: str,
        consent_confirmed: bool,
    ) -> dict[str, Any]:
        if not consent_confirmed:
            raise PermissionError("Explicit confirmation of the right to import this data is required")
        if not source_id.strip():
            raise ValueError("source_id must not be empty")
        if len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
            raise ValueError("CSV content exceeds the 1 MB limit")
        try:
            reader = csv.DictReader(io.StringIO(csv_text))
            required = {"kind", "name"}
            headers = set(reader.fieldnames or [])
            if not required.issubset(headers):
                raise ValueError("CSV must contain kind and name columns")
            allowed = {"kind", "name", "description", "tags"}
            if headers - allowed:
                raise ValueError(f"Unsupported CSV columns: {', '.join(sorted(headers - allowed))}")
            rows: list[dict[str, Any]] = []
            for line_number, row in enumerate(reader, start=2):
                if line_number > MAX_CSV_ROWS + 1:
                    raise ValueError(f"CSV exceeds the {MAX_CSV_ROWS} row limit")
                if None in row:
                    raise ValueError(f"Too many CSV values on line {line_number}")
                kind, name = (row.get("kind") or "").strip(), (row.get("name") or "").strip()
                if kind not in store.KINDS or not name:
                    raise ValueError(f"Invalid kind or empty name on CSV line {line_number}")
                rows.append({
                    "kind": kind, "name": name,
                    "description": (row.get("description") or "").strip(),
                    "attributes": {"tags": [tag.strip() for tag in (row.get("tags") or "").split(",") if tag.strip()]},
                    "source": source_id.strip(),
                })
        except csv.Error as exc:
            raise ValueError(f"Invalid CSV: {exc}") from exc
        if not rows:
            raise ValueError("CSV contains no data rows")

        now, import_id = self._now(), str(uuid4())
        with self._connect() as db:
            db.execute("""INSERT INTO intelligence_sources
                (source_id,name,source_type,consent_confirmed,created_at)
                VALUES (?,?, 'local_csv', 1, ?)
                ON CONFLICT(source_id) DO UPDATE SET consent_confirmed=1""",
                (source_id.strip(), source_id.strip(), now))
        imported = [store.create_record(**row) for row in rows]
        with self._connect() as db:
            db.execute("INSERT INTO intelligence_imports VALUES (?,?,?,?,?)",
                       (import_id, source_id.strip(), len(imported), now, "completed"))
            db.execute("""UPDATE intelligence_sources
                SET last_import_at=?, imported_records=imported_records+? WHERE source_id=?""",
                (now, len(imported), source_id.strip()))
        return {"import_id": import_id, "source_id": source_id.strip(),
                "imported_count": len(imported), "records": imported}

    def list_sources(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM intelligence_sources ORDER BY created_at DESC").fetchall()
        return [{**dict(row), "consent_confirmed": bool(row["consent_confirmed"])} for row in rows]

    def list_imports(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT * FROM intelligence_imports ORDER BY imported_at DESC LIMIT ?", (limit,)
            ).fetchall()]

    @staticmethod
    def export_csv(records: list[dict[str, Any]]) -> str:
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=["kind", "name", "description", "tags", "source"])
        writer.writeheader()
        for record in records:
            tags = record.get("attributes", {}).get("tags", [])
            writer.writerow({
                "kind": record["kind"], "name": record["name"],
                "description": record.get("description", ""),
                "tags": ",".join(str(tag) for tag in tags), "source": record.get("source", ""),
            })
        return output.getvalue()
