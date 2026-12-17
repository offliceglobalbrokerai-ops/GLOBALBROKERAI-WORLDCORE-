"""SQLite persistence for PICO numeric observations."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from worldcore.pico.analytics import MetricSeries, analyze_series


class PicoStore:
    """Persist validated PICO observations in the shared local SQLite database."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS pico_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    metric_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    value REAL NOT NULL,
                    observed_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_pico_metric_id_id
                ON pico_observations(metric_id, id)
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def record_series(self, series: MetricSeries) -> int:
        """Validate and atomically append every observation in a series."""
        analyze_series(series)
        observed_at = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO pico_observations(metric_id, source, value, observed_at)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (series.metric_id, series.source, value, observed_at)
                    for value in series.values
                ],
            )
        return len(series.values)

    def list_observations(
        self, metric_id: str, limit: int = 100
    ) -> list[dict[str, object]]:
        if not metric_id.strip():
            raise ValueError("metric_id must not be empty")
        if not 1 <= limit <= 10_000:
            raise ValueError("limit must be between 1 and 10000")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT metric_id, source, value, observed_at
                FROM pico_observations
                WHERE metric_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (metric_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def delete_metric(self, metric_id: str) -> int:
        """Delete all observations for one metric and return the deleted row count."""
        if not metric_id.strip():
            raise ValueError("metric_id must not be empty")
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM pico_observations WHERE metric_id = ?",
                (metric_id,),
            )
            return cursor.rowcount

    def list_metrics(self) -> list[dict[str, object]]:
        """Return a compact catalogue of metrics currently stored."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT metric_id, COUNT(*) AS observation_count,
                       MIN(observed_at) AS first_observed_at,
                       MAX(observed_at) AS last_observed_at,
                       COUNT(DISTINCT source) AS source_count
                FROM pico_observations
                GROUP BY metric_id
                ORDER BY metric_id ASC
                """
            ).fetchall()
        return [dict(row) for row in rows]
