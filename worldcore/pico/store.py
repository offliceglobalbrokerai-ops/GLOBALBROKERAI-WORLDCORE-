"""SQLite persistence for PICO numeric observations with optional tenant isolation."""
from __future__ import annotations
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from worldcore.pico.analytics import MetricSeries, analyze_series

class PicoStore:
    """Persist validated PICO observations; tenant-scoped calls never include legacy rows."""
    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS pico_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT, metric_id TEXT NOT NULL,
                source TEXT NOT NULL, value REAL NOT NULL, observed_at TEXT NOT NULL,
                tenant_id TEXT, owner_user_id TEXT)""")
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(pico_observations)")}
            if "tenant_id" not in columns:
                connection.execute("ALTER TABLE pico_observations ADD COLUMN tenant_id TEXT")
            if "owner_user_id" not in columns:
                connection.execute("ALTER TABLE pico_observations ADD COLUMN owner_user_id TEXT")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_pico_metric_id_id ON pico_observations(metric_id, id)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_pico_tenant_metric_id ON pico_observations(tenant_id, metric_id, id)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_pico_owner_metric_id ON pico_observations(owner_user_id, metric_id, id)")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def record_series(
        self, series: MetricSeries, *, tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> int:
        analyze_series(series)
        if tenant_id is not None and not tenant_id.strip():
            raise ValueError("tenant_id must not be empty")
        if owner_user_id is not None and not owner_user_id.strip():
            raise ValueError("owner_user_id must not be empty")
        observed_at = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.executemany(
                """INSERT INTO pico_observations
                   (metric_id, source, value, observed_at, tenant_id, owner_user_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [(series.metric_id, series.source, value, observed_at, tenant_id, owner_user_id) for value in series.values],
            )
        return len(series.values)

    def list_observations(
        self, metric_id: str, limit: int = 100, *, tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, object]]:
        if not metric_id.strip():
            raise ValueError("metric_id must not be empty")
        if not 1 <= limit <= 10_000:
            raise ValueError("limit must be between 1 and 10000")
        clauses = ["metric_id = ?"]
        parameters: list[object] = [metric_id]
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            parameters.append(owner_user_id)
        parameters.append(limit)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT metric_id, source, value, observed_at FROM pico_observations WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def delete_metric(
        self, metric_id: str, *, tenant_id: str | None = None,
        owner_user_id: str | None = None,
    ) -> int:
        if not metric_id.strip():
            raise ValueError("metric_id must not be empty")
        clauses = ["metric_id = ?"]
        parameters: list[object] = [metric_id]
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            parameters.append(owner_user_id)
        with self._connect() as connection:
            cursor = connection.execute(
                f"DELETE FROM pico_observations WHERE {' AND '.join(clauses)}", parameters
            )
            return cursor.rowcount

    def list_metrics(
        self, *, tenant_id: str | None = None, owner_user_id: str | None = None,
    ) -> list[dict[str, object]]:
        clauses: list[str] = []
        parameters: list[object] = []
        if tenant_id is not None:
            clauses.append("tenant_id = ?")
            parameters.append(tenant_id)
        if owner_user_id is not None:
            clauses.append("owner_user_id = ?")
            parameters.append(owner_user_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        query = "SELECT metric_id, COUNT(*) AS observation_count, MIN(observed_at) AS first_observed_at, MAX(observed_at) AS last_observed_at, COUNT(DISTINCT source) AS source_count FROM pico_observations"
        with self._connect() as connection:
            rows = connection.execute(
                query + where + " GROUP BY metric_id ORDER BY metric_id ASC", parameters
            ).fetchall()
        return [dict(row) for row in rows]
