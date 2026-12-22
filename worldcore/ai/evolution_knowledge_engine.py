"""Persistent, owner-scoped knowledge records derived from evolution evidence.

Only finalized ledger experiments can be captured. Records are immutable and
contain structured evidence summaries, not executable code or model-generated
claims presented as facts.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from worldcore.ai.evolution_intelligence_analyzer import EvolutionIntelligenceAnalyzer
from worldcore.ai.evolution_ledger import EvolutionLedger


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False,
    )


@dataclass(frozen=True)
class EvolutionKnowledgeRecord:
    record_id: str
    owner_id: str
    experiment_id: str
    component: str
    target_metric: str
    direction: str
    experiment_status: str
    hypothesis: str
    evidence_fingerprint: str
    evidence: dict[str, Any]
    captured_at: str


class EvolutionKnowledgeEngine:
    """Store, deduplicate and retrieve finalized evolution evidence by owner."""

    def __init__(
        self,
        ledger: EvolutionLedger,
        database_path: str | Path | None = None,
    ) -> None:
        if not isinstance(ledger, EvolutionLedger):
            raise TypeError("ledger must be an EvolutionLedger instance")
        self.ledger = ledger
        self.analyzer = EvolutionIntelligenceAnalyzer(ledger)
        self.database_path = str(
            database_path if database_path is not None
            else ledger.database_path + ".knowledge"
        )
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(
                parents=True, exist_ok=True
            )
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS evolution_knowledge (
                        record_id TEXT PRIMARY KEY,
                        owner_id TEXT NOT NULL,
                        experiment_id TEXT NOT NULL,
                        component TEXT NOT NULL,
                        target_metric TEXT NOT NULL,
                        direction TEXT NOT NULL,
                        experiment_status TEXT NOT NULL,
                        hypothesis TEXT NOT NULL,
                        evidence_fingerprint TEXT NOT NULL,
                        evidence_json TEXT NOT NULL,
                        captured_at TEXT NOT NULL,
                        UNIQUE(owner_id, experiment_id)
                    )
                """)
                connection.execute("""
                    CREATE INDEX IF NOT EXISTS idx_evolution_knowledge_lookup
                    ON evolution_knowledge(owner_id, component, target_metric, captured_at DESC)
                """)

    @staticmethod
    def _record(row: sqlite3.Row) -> EvolutionKnowledgeRecord:
        return EvolutionKnowledgeRecord(
            record_id=row["record_id"],
            owner_id=row["owner_id"],
            experiment_id=row["experiment_id"],
            component=row["component"],
            target_metric=row["target_metric"],
            direction=row["direction"],
            experiment_status=row["experiment_status"],
            hypothesis=row["hypothesis"],
            evidence_fingerprint=row["evidence_fingerprint"],
            evidence=json.loads(row["evidence_json"]),
            captured_at=row["captured_at"],
        )

    def capture(self, experiment_id: str, *, owner_id: str) -> EvolutionKnowledgeRecord:
        """Capture a finalized experiment once; reject incomplete or mutable evidence."""
        experiment = self.ledger.get_experiment(experiment_id, owner_id=owner_id)
        if experiment is None:
            raise KeyError("experiment not found")
        if experiment.status == "awaiting_measurements":
            raise ValueError("only finalized experiments can be captured")
        analysis = self.analyzer.analyze(experiment_id, owner_id=owner_id)
        if not analysis.evidence_complete:
            raise ValueError("experiment evidence is incomplete")
        if experiment.status not in {"verified_for_human_review", "rejected"}:
            raise ValueError("experiment has an unsupported final status")

        evidence = {
            "schema_version": 1,
            "analysis": asdict(analysis),
            "ledger_decision": experiment.decision,
        }
        evidence_json = _canonical_json(evidence)
        if len(evidence_json.encode("utf-8")) > 128 * 1024:
            raise ValueError("knowledge evidence exceeds 128 KiB")
        fingerprint = hashlib.sha256(evidence_json.encode("utf-8")).hexdigest()
        record_id = hashlib.sha256(
            f"{owner_id}\0{experiment_id}".encode("utf-8")
        ).hexdigest()
        captured_at = _utc_now()

        with closing(self._connect()) as connection:
            with connection:
                existing = connection.execute(
                    "SELECT * FROM evolution_knowledge WHERE owner_id = ? AND experiment_id = ?",
                    (owner_id, experiment_id),
                ).fetchone()
                if existing is not None:
                    if existing["evidence_fingerprint"] != fingerprint:
                        raise ValueError(
                            "captured knowledge is immutable and differs from current evidence"
                        )
                    return self._record(existing)
                connection.execute(
                    """INSERT INTO evolution_knowledge
                    (record_id, owner_id, experiment_id, component, target_metric,
                     direction, experiment_status, hypothesis, evidence_fingerprint,
                     evidence_json, captured_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        record_id, owner_id, experiment.experiment_id,
                        experiment.component, experiment.target_metric,
                        experiment.direction, experiment.status, experiment.hypothesis,
                        fingerprint, evidence_json, captured_at,
                    ),
                )
                row = connection.execute(
                    "SELECT * FROM evolution_knowledge WHERE record_id = ?",
                    (record_id,),
                ).fetchone()
        return self._record(row)

    def get(self, record_id: str, *, owner_id: str) -> EvolutionKnowledgeRecord | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM evolution_knowledge WHERE record_id = ? AND owner_id = ?",
                (record_id, owner_id),
            ).fetchone()
        return self._record(row) if row else None

    def find_similar(
        self,
        *,
        owner_id: str,
        component: str,
        target_metric: str,
        direction: str,
        limit: int = 20,
    ) -> tuple[EvolutionKnowledgeRecord, ...]:
        """Find prior records with matching component, metric and optimization direction."""
        if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 200:
            raise ValueError("owner_id must be a non-empty string of at most 200 characters")
        for value, label, maximum in (
            (component, "component", 160),
            (target_metric, "target_metric", 80),
            (direction, "direction", 10),
        ):
            if not isinstance(value, str) or not value.strip() or len(value) > maximum:
                raise ValueError(f"{label} is invalid")
        if direction not in {"higher", "lower"}:
            raise ValueError("direction must be 'higher' or 'lower'")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """SELECT * FROM evolution_knowledge
                WHERE owner_id = ? AND component = ? AND target_metric = ? AND direction = ?
                ORDER BY captured_at DESC, record_id LIMIT ?""",
                (owner_id.strip(), component.strip(), target_metric.strip(), direction, limit),
            ).fetchall()
        return tuple(self._record(row) for row in rows)

    def list_recent(
        self, *, owner_id: str, limit: int = 20
    ) -> tuple[EvolutionKnowledgeRecord, ...]:
        if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 200:
            raise ValueError("owner_id must be a non-empty string of at most 200 characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                """SELECT * FROM evolution_knowledge WHERE owner_id = ?
                ORDER BY captured_at DESC, record_id LIMIT ?""",
                (owner_id.strip(), limit),
            ).fetchall()
        return tuple(self._record(row) for row in rows)
