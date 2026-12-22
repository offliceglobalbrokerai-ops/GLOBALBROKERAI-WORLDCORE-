"""Evidence ledger for controlled, reproducible WORLD CORE X evolution experiments.

The ledger records measurements and gate decisions. It never executes candidate
code, edits source branches, or approves merges and deployments.
"""
from __future__ import annotations

import json
import math
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Mapping
from uuid import uuid4


MEASUREMENT_ROLES = frozenset({"baseline", "candidate", "replication"})
EXPERIMENT_STATUSES = frozenset({
    "awaiting_measurements",
    "verified_for_human_review",
    "rejected",
})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _nonempty(value: str, field: str, limit: int = 500) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"{field} must be a non-empty string of at most {limit} characters")
    return value.strip()


def _metrics(value: Mapping[str, int | float]) -> dict[str, float]:
    if not isinstance(value, Mapping) or not value:
        raise ValueError("metrics must be a non-empty mapping")
    normalized: dict[str, float] = {}
    if len(value) > 64:
        raise ValueError("at most 64 metrics may be recorded")
    for key, raw in value.items():
        name = _nonempty(key, "metric name", 80)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"metric {name} must be numeric")
        number = float(raw)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"metric {name} must be finite and non-negative")
        normalized[name] = number
    return normalized


@dataclass(frozen=True)
class Experiment:
    experiment_id: str
    owner_id: str
    component: str
    hypothesis: str
    baseline_commit: str
    candidate_ref: str
    target_metric: str
    direction: str
    minimum_improvement_pct: float
    status: str
    created_at: str
    decision: dict[str, Any] | None


@dataclass(frozen=True)
class Measurement:
    measurement_id: str
    experiment_id: str
    role: str
    run_id: str
    commit_ref: str
    metrics: dict[str, float]
    correctness_passed: bool
    security_passed: bool
    environment: dict[str, Any]
    recorded_at: str


class EvolutionLedger:
    """SQLite ledger with immutable run records and explicit acceptance gates."""

    def __init__(self, database_path: str | Path = "data/evolution_ledger.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection


    @contextmanager
    def _managed_connection(self):
        """Commit/rollback transactions and always close the SQLite handle."""
        with closing(self._connect()) as connection:
            with connection:
                yield connection

    def _initialize(self) -> None:
        with self._lock, self._managed_connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS evolution_experiments (
                    experiment_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    component TEXT NOT NULL,
                    hypothesis TEXT NOT NULL,
                    baseline_commit TEXT NOT NULL,
                    candidate_ref TEXT NOT NULL,
                    target_metric TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK(direction IN ('higher', 'lower')),
                    minimum_improvement_pct REAL NOT NULL,
                    status TEXT NOT NULL,
                    decision_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS evolution_measurements (
                    measurement_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL REFERENCES evolution_experiments(experiment_id),
                    role TEXT NOT NULL CHECK(role IN ('baseline', 'candidate', 'replication')),
                    run_id TEXT NOT NULL UNIQUE,
                    commit_ref TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    correctness_passed INTEGER NOT NULL CHECK(correctness_passed IN (0, 1)),
                    security_passed INTEGER NOT NULL CHECK(security_passed IN (0, 1)),
                    environment_json TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    UNIQUE(experiment_id, role)
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_evolution_owner_created
                ON evolution_experiments(owner_id, created_at DESC)
            """)

    @staticmethod
    def _experiment(row: sqlite3.Row) -> Experiment:
        return Experiment(
            experiment_id=row["experiment_id"],
            owner_id=row["owner_id"],
            component=row["component"],
            hypothesis=row["hypothesis"],
            baseline_commit=row["baseline_commit"],
            candidate_ref=row["candidate_ref"],
            target_metric=row["target_metric"],
            direction=row["direction"],
            minimum_improvement_pct=row["minimum_improvement_pct"],
            status=row["status"],
            created_at=row["created_at"],
            decision=json.loads(row["decision_json"]) if row["decision_json"] else None,
        )

    @staticmethod
    def _measurement(row: sqlite3.Row) -> Measurement:
        return Measurement(
            measurement_id=row["measurement_id"],
            experiment_id=row["experiment_id"],
            role=row["role"],
            run_id=row["run_id"],
            commit_ref=row["commit_ref"],
            metrics=json.loads(row["metrics_json"]),
            correctness_passed=bool(row["correctness_passed"]),
            security_passed=bool(row["security_passed"]),
            environment=json.loads(row["environment_json"]),
            recorded_at=row["recorded_at"],
        )

    def create_experiment(
        self,
        *,
        owner_id: str,
        component: str,
        hypothesis: str,
        baseline_commit: str,
        candidate_ref: str,
        target_metric: str,
        direction: str = "higher",
        minimum_improvement_pct: float = 1.0,
    ) -> Experiment:
        owner = _nonempty(owner_id, "owner_id", 200)
        component_name = _nonempty(component, "component", 160)
        proposal = _nonempty(hypothesis, "hypothesis", 4000)
        baseline = _nonempty(baseline_commit, "baseline_commit", 200)
        candidate = _nonempty(candidate_ref, "candidate_ref", 300)
        metric = _nonempty(target_metric, "target_metric", 80)
        if not isinstance(direction, str) or direction not in {"higher", "lower"}:
            raise ValueError("direction must be 'higher' or 'lower'")
        if (
            isinstance(minimum_improvement_pct, bool)
            or not isinstance(minimum_improvement_pct, (int, float))
            or not math.isfinite(minimum_improvement_pct)
            or not 0 <= minimum_improvement_pct <= 10000
        ):
            raise ValueError("minimum_improvement_pct must be between 0 and 10000")
        now = _now()
        experiment_id = str(uuid4())
        with self._lock, self._managed_connection() as connection:
            connection.execute(
                """INSERT INTO evolution_experiments
                (experiment_id, owner_id, component, hypothesis, baseline_commit,
                 candidate_ref, target_metric, direction, minimum_improvement_pct,
                 status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'awaiting_measurements', ?, ?)""",
                (experiment_id, owner, component_name, proposal, baseline, candidate,
                 metric, direction, float(minimum_improvement_pct), now, now),
            )
            row = connection.execute(
                "SELECT * FROM evolution_experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
        return self._experiment(row)

    def record_measurement(
        self,
        experiment_id: str,
        *,
        owner_id: str,
        role: str,
        run_id: str,
        commit_ref: str,
        metrics: Mapping[str, int | float],
        correctness_passed: bool,
        security_passed: bool,
        environment: Mapping[str, Any],
    ) -> Measurement:
        if not isinstance(role, str) or role not in MEASUREMENT_ROLES:
            raise ValueError("role must be baseline, candidate, or replication")
        if not isinstance(correctness_passed, bool) or not isinstance(security_passed, bool):
            raise ValueError("correctness_passed and security_passed must be booleans")
        if not isinstance(environment, Mapping) or not environment:
            raise ValueError("environment metadata is required for reproducibility")
        normalized_metrics = _metrics(metrics)
        normalized_environment = json.loads(_json(dict(environment)))
        run = _nonempty(run_id, "run_id", 200)
        commit = _nonempty(commit_ref, "commit_ref", 300)
        now = _now()
        measurement_id = str(uuid4())
        with self._lock, self._managed_connection() as connection:
            experiment = connection.execute(
                "SELECT status FROM evolution_experiments WHERE experiment_id = ? AND owner_id = ?",
                (experiment_id, _nonempty(owner_id, "owner_id", 200)),
            ).fetchone()
            if experiment is None:
                raise KeyError("experiment not found")
            if experiment["status"] != "awaiting_measurements":
                raise ValueError("measurements are immutable after a gate decision")
            connection.execute(
                """INSERT INTO evolution_measurements
                (measurement_id, experiment_id, role, run_id, commit_ref, metrics_json,
                 correctness_passed, security_passed, environment_json, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (measurement_id, experiment_id, role, run, commit, _json(normalized_metrics),
                 int(correctness_passed), int(security_passed),
                 _json(normalized_environment), now),
            )
            row = connection.execute(
                "SELECT * FROM evolution_measurements WHERE measurement_id = ?",
                (measurement_id,),
            ).fetchone()
        return self._measurement(row)

    def list_measurements(self, experiment_id: str, *, owner_id: str) -> list[Measurement]:
        with self._lock, self._managed_connection() as connection:
            rows = connection.execute(
                """SELECT m.* FROM evolution_measurements m
                JOIN evolution_experiments e ON e.experiment_id = m.experiment_id
                WHERE m.experiment_id = ? AND e.owner_id = ?
                ORDER BY CASE m.role WHEN 'baseline' THEN 0 WHEN 'candidate' THEN 1 ELSE 2 END""",
                (experiment_id, owner_id),
            ).fetchall()
        return [self._measurement(row) for row in rows]

    def evaluate(self, experiment_id: str, *, owner_id: str) -> Experiment:
        with self._lock, self._managed_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM evolution_experiments WHERE experiment_id = ? AND owner_id = ?",
                (experiment_id, owner_id),
            ).fetchone()
            if row is None:
                connection.rollback()
                raise KeyError("experiment not found")
            if row["status"] != "awaiting_measurements":
                connection.rollback()
                raise ValueError("experiment already has a final gate decision")
            measurements = connection.execute(
                "SELECT * FROM evolution_measurements WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchall()
            by_role = {item["role"]: item for item in measurements}
            missing = sorted(MEASUREMENT_ROLES - by_role.keys())
            reasons: list[str] = []
            improvement: float | None = None
            if missing:
                reasons.append("missing_measurements:" + ",".join(missing))
            else:
                baseline = by_role["baseline"]
                candidate = by_role["candidate"]
                replication = by_role["replication"]
                for label, item in by_role.items():
                    if not item["correctness_passed"]:
                        reasons.append(f"{label}_correctness_failed")
                    if not item["security_passed"]:
                        reasons.append(f"{label}_security_failed")
                    if row["target_metric"] not in json.loads(item["metrics_json"]):
                        reasons.append(f"{label}_target_metric_missing")
                environments = {item["environment_json"] for item in by_role.values()}
                if len(environments) != 1:
                    reasons.append("environment_mismatch")
                if not reasons:
                    base_value = json.loads(baseline["metrics_json"])[row["target_metric"]]
                    candidate_value = json.loads(candidate["metrics_json"])[row["target_metric"]]
                    replicated_value = json.loads(replication["metrics_json"])[row["target_metric"]]
                    if row["direction"] == "higher":
                        improvement = (
                            100.0 if base_value == 0 and candidate_value > 0
                            else 0.0 if base_value == 0
                            else (candidate_value - base_value) / abs(base_value) * 100.0
                        )
                    else:
                        improvement = (
                            0.0 if base_value == 0 and candidate_value >= base_value
                            else -100.0 if base_value == 0
                            else (base_value - candidate_value) / abs(base_value) * 100.0
                        )
                    if improvement < row["minimum_improvement_pct"]:
                        reasons.append("minimum_improvement_not_met")
                    tolerance = max(abs(candidate_value) * 0.05, 1e-9)
                    if abs(replicated_value - candidate_value) > tolerance:
                        reasons.append("independent_replication_mismatch")
                    if candidate["commit_ref"] != row["candidate_ref"]:
                        reasons.append("candidate_commit_mismatch")
                    if baseline["commit_ref"] != row["baseline_commit"]:
                        reasons.append("baseline_commit_mismatch")
                    if replication["commit_ref"] != row["candidate_ref"]:
                        reasons.append("replication_commit_mismatch")
            accepted = not reasons
            decision = {
                "accepted_for_human_review": accepted,
                "reasons": reasons,
                "improvement_pct": improvement,
                "automatic_merge": False,
                "automatic_deployment": False,
                "evaluated_at": _now(),
            }
            status = "verified_for_human_review" if accepted else "rejected"
            connection.execute(
                """UPDATE evolution_experiments SET status = ?, decision_json = ?, updated_at = ?
                WHERE experiment_id = ? AND owner_id = ?""",
                (status, _json(decision), decision["evaluated_at"], experiment_id, owner_id),
            )
            updated = connection.execute(
                "SELECT * FROM evolution_experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            connection.commit()
        return self._experiment(updated)

    def get_experiment(self, experiment_id: str, *, owner_id: str) -> Experiment | None:
        with self._lock, self._managed_connection() as connection:
            row = connection.execute(
                "SELECT * FROM evolution_experiments WHERE experiment_id = ? AND owner_id = ?",
                (experiment_id, owner_id),
            ).fetchone()
        return self._experiment(row) if row else None
