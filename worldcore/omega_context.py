"""Persistent context memory for OMEGA decisions, module relations and reviews.

This store records reviewable context metadata. It does not execute plans,
authorize module changes, or replace the kernel audit log.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


class OmegaContextStore:
    """SQLite-backed decision memory and conflict register for OMEGA."""

    def __init__(self, database_path: str | Path = ":memory:") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_uri = None
        self._memory_anchor = None
        if self.database_path == ":memory:":
            self._memory_uri = f"file:omega_context_{uuid4().hex}?mode=memory&cache=shared"
            self._memory_anchor = sqlite3.connect(self._memory_uri, uri=True, timeout=10)
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS omega_context_decisions (
                    decision_id TEXT PRIMARY KEY,
                    subject TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'system'
                );
                CREATE INDEX IF NOT EXISTS idx_omega_context_decisions_subject
                    ON omega_context_decisions(subject, created_at);
                CREATE TABLE IF NOT EXISTS omega_module_relations (
                    relation_id TEXT PRIMARY KEY,
                    source_module TEXT NOT NULL,
                    target_module TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'system',
                    UNIQUE(tenant_id, source_module, target_module, relation)
                );
                CREATE TABLE IF NOT EXISTS omega_agent_reviews (
                    review_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected','needs_revision','pending')),
                    findings TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    tenant_id TEXT NOT NULL DEFAULT 'system'
                );
                CREATE INDEX IF NOT EXISTS idx_omega_agent_reviews_task
                    ON omega_agent_reviews(task_id, created_at);
                CREATE TABLE IF NOT EXISTS omega_context_conflicts (
                    conflict_id TEXT PRIMARY KEY,
                    subject TEXT NOT NULL,
                    description TEXT NOT NULL,
                    severity TEXT NOT NULL CHECK(severity IN ('low','medium','high','critical')),
                    source_type TEXT NOT NULL,
                    source_id TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open','resolved','dismissed')),
                    resolution TEXT,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT,
                    tenant_id TEXT NOT NULL DEFAULT 'system'
                );
                CREATE INDEX IF NOT EXISTS idx_omega_context_conflicts_status
                    ON omega_context_conflicts(status, severity, created_at);
                """
            )

            with self._connect() as migration_db:
                migration_db.execute("BEGIN IMMEDIATE")
                for table in (
                    "omega_context_decisions",
                    "omega_context_conflicts",
                    "omega_agent_reviews",
                ):
                    columns = {
                        row["name"] for row in migration_db.execute(
                            f"PRAGMA table_info({table})"
                        ).fetchall()
                    }
                    if "tenant_id" not in columns:
                        migration_db.execute(
                            f"ALTER TABLE {table} "
                            "ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'system'"
                        )

                relation_columns = {
                    row["name"] for row in migration_db.execute(
                        "PRAGMA table_info(omega_module_relations)"
                    ).fetchall()
                }
                if "tenant_id" not in relation_columns:
                    migration_db.execute(
                        "ALTER TABLE omega_module_relations RENAME TO omega_module_relations_legacy"
                    )
                    migration_db.execute(
                        """CREATE TABLE omega_module_relations (
                            relation_id TEXT PRIMARY KEY,
                            source_module TEXT NOT NULL,
                            target_module TEXT NOT NULL,
                            relation TEXT NOT NULL,
                            rationale TEXT NOT NULL,
                            created_at TEXT NOT NULL,
                            tenant_id TEXT NOT NULL DEFAULT 'system',
                            UNIQUE(tenant_id, source_module, target_module, relation)
                        )"""
                    )
                    migration_db.execute(
                        """INSERT INTO omega_module_relations
                           (relation_id,source_module,target_module,relation,rationale,created_at,tenant_id)
                           SELECT relation_id,source_module,target_module,relation,rationale,created_at,'system'
                           FROM omega_module_relations_legacy"""
                    )
                    migration_db.execute("DROP TABLE omega_module_relations_legacy")
                else:
                    migration_db.execute(
                        """CREATE UNIQUE INDEX IF NOT EXISTS
                           idx_omega_module_relations_tenant_unique
                           ON omega_module_relations(tenant_id,source_module,target_module,relation)"""
                    )

                migration_db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_omega_decisions_tenant_subject "
                    "ON omega_context_decisions(tenant_id,subject,created_at)"
                )
                migration_db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_omega_conflicts_tenant_status "
                    "ON omega_context_conflicts(tenant_id,status,severity,created_at)"
                )
                migration_db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_omega_relations_tenant_source "
                    "ON omega_module_relations(tenant_id,source_module,target_module)"
                )
                migration_db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_omega_agent_reviews_tenant_task "
                    "ON omega_agent_reviews(tenant_id,task_id,created_at)"
                )

    def _connect(self) -> sqlite3.Connection:
        if self._memory_uri is not None:
            db = sqlite3.connect(self._memory_uri, uri=True, timeout=10)
        else:
            db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def record_decision(
        self, subject: str, decision: str, rationale: str = "",
        evidence: list[dict[str, Any]] | None = None, actor: str = "omega",
        tenant_id: str = "system",
    ) -> dict[str, Any]:
        if not subject.strip() or not decision.strip() or not actor.strip():
            raise ValueError("subject, decision and actor are required")
        if evidence is not None and not isinstance(evidence, list):
            raise ValueError("evidence must be a list")
        decision_id, now = str(uuid4()), self._now()
        conflict = None
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT decision_id, decision FROM omega_context_decisions "
                "WHERE subject=? AND tenant_id=? ORDER BY created_at DESC LIMIT 1",
                (subject.strip(), tenant_id.strip() or "system"),
            ).fetchone()
            db.execute(
                """INSERT INTO omega_context_decisions
                   (decision_id,subject,decision,rationale,evidence,actor,created_at,tenant_id)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (decision_id, subject.strip(), decision.strip(), rationale,
                 self._json(evidence or []), actor.strip(), now, tenant_id.strip() or "system"),
            )
            if previous is not None and previous["decision"] != decision.strip():
                conflict_id = str(uuid4())
                description = (
                    f"New decision '{decision.strip()}' differs from prior decision "
                    f"'{previous['decision']}'. Review both before acting."
                )
                db.execute(
                    "INSERT INTO omega_context_conflicts "
                    "(conflict_id,subject,description,severity,source_type,source_id,status,created_at,tenant_id) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (conflict_id, subject.strip(), description, "high",
                     "decision", decision_id, "open", now, tenant_id.strip() or "system"),
                )
                conflict = {
                    "conflict_id": conflict_id, "subject": subject.strip(),
                    "description": description, "severity": "high", "status": "open",
                    "tenant_id": tenant_id.strip() or "system",
                }
        return {
            "decision_id": decision_id, "subject": subject.strip(),
            "decision": decision.strip(), "rationale": rationale,
            "evidence": evidence or [], "actor": actor.strip(),
            "created_at": now, "tenant_id": tenant_id.strip() or "system",
            "conflict": conflict,
        }

    def list_decisions(
        self, subject: str | None = None, limit: int = 100,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            clauses = []
            parameters: list[Any] = []
            if subject is not None:
                clauses.append("subject=?")
                parameters.append(subject)
            if tenant_id is not None:
                clauses.append("tenant_id=?")
                parameters.append(tenant_id)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = db.execute(
                f"SELECT * FROM omega_context_decisions{where} "
                "ORDER BY created_at DESC LIMIT ?",
                (*parameters, limit),
            ).fetchall()
        return [{**dict(row), "evidence": json.loads(row["evidence"])} for row in rows]

    def link_modules(
        self, source_module: str, target_module: str, relation: str, rationale: str = "",
        tenant_id: str = "system",
    ) -> dict[str, Any]:
        if not source_module.strip() or not target_module.strip() or source_module == target_module:
            raise ValueError("two distinct module identifiers are required")
        if not relation.strip():
            raise ValueError("relation is required")
        relation_id, now = str(uuid4()), self._now()
        with self._connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO omega_module_relations
                   (relation_id,source_module,target_module,relation,rationale,created_at,tenant_id)
                   VALUES (?,?,?,?,?,?,?)""",
                (relation_id, source_module.strip(), target_module.strip(),
                 relation.strip(), rationale, now, tenant_id.strip() or "system"),
            )
            row = db.execute(
                """SELECT * FROM omega_module_relations
                   WHERE source_module=? AND target_module=? AND relation=? AND tenant_id=?""",
                (source_module.strip(), target_module.strip(), relation.strip(),
                 tenant_id.strip() or "system"),
            ).fetchone()
        return dict(row)

    def list_module_relations(
        self, module_id: str | None = None, limit: int = 500,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            clauses = []
            parameters: list[Any] = []
            if module_id is not None:
                clauses.append("(source_module=? OR target_module=?)")
                parameters.extend((module_id, module_id))
            if tenant_id is not None:
                clauses.append("tenant_id=?")
                parameters.append(tenant_id)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = db.execute(
                f"SELECT * FROM omega_module_relations{where} "
                "ORDER BY created_at DESC LIMIT ?",
                (*parameters, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_agent_review(
        self, task_id: str, agent_id: str, outcome: str, findings: str = "",
        evidence: list[dict[str, Any]] | None = None, reviewer: str = "omega",
        tenant_id: str = "system",
    ) -> dict[str, Any]:
        if not task_id.strip() or not agent_id.strip() or not reviewer.strip():
            raise ValueError("task_id, agent_id and reviewer are required")
        if outcome not in {"accepted", "rejected", "needs_revision", "pending"}:
            raise ValueError("unsupported review outcome")
        if evidence is not None and not isinstance(evidence, list):
            raise ValueError("evidence must be a list")
        review_id, now = str(uuid4()), self._now()
        item = {
            "review_id": review_id, "task_id": task_id.strip(),
            "agent_id": agent_id.strip(), "outcome": outcome, "findings": findings,
            "evidence": evidence or [], "reviewer": reviewer.strip(), "created_at": now,
            "tenant_id": tenant_id.strip() if tenant_id.strip() else "system",
        }
        with self._connect() as db:
            db.execute(
                """INSERT INTO omega_agent_reviews
                   (review_id,task_id,agent_id,outcome,findings,evidence,reviewer,created_at,tenant_id)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (review_id, item["task_id"], item["agent_id"], outcome, findings,
                 self._json(evidence or []), reviewer.strip(), now, item["tenant_id"]),
            )
        return item

    def list_agent_reviews(
        self, task_id: str | None = None, limit: int = 100,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            clauses = []
            parameters: list[Any] = []
            if task_id is not None:
                clauses.append("task_id=?")
                parameters.append(task_id)
            if tenant_id is not None:
                clauses.append("tenant_id=?")
                parameters.append(tenant_id)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = db.execute(
                f"SELECT * FROM omega_agent_reviews{where} "
                "ORDER BY created_at DESC LIMIT ?",
                (*parameters, limit),
            ).fetchall()
        return [{**dict(row), "evidence": json.loads(row["evidence"])} for row in rows]

    def create_conflict(
        self, subject: str, description: str, severity: str = "medium",
        source_type: str = "manual", source_id: str = "omega",
        tenant_id: str = "system",
    ) -> dict[str, Any]:
        if not subject.strip() or not description.strip():
            raise ValueError("subject and description are required")
        if severity not in {"low", "medium", "high", "critical"}:
            raise ValueError("unsupported conflict severity")
        if not source_type.strip() or not source_id.strip():
            raise ValueError("source_type and source_id are required")
        item = {
            "conflict_id": str(uuid4()), "subject": subject.strip(),
            "description": description.strip(), "severity": severity,
            "source_type": source_type.strip(), "source_id": source_id.strip(),
            "status": "open", "resolution": None, "created_at": self._now(),
            "resolved_at": None, "tenant_id": tenant_id.strip() or "system",
        }
        with self._connect() as db:
            db.execute(
                """INSERT INTO omega_context_conflicts
                   (conflict_id,subject,description,severity,source_type,source_id,status,
                    resolution,created_at,resolved_at,tenant_id)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                tuple(item.values()),
            )
        return item

    def list_conflicts(
        self, status: str | None = None, limit: int = 100,
        tenant_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if status is not None and status not in {"open", "resolved", "dismissed"}:
            raise ValueError("unsupported conflict status")
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            clauses = []
            parameters: list[Any] = []
            if status is not None:
                clauses.append("status=?")
                parameters.append(status)
            if tenant_id is not None:
                clauses.append("tenant_id=?")
                parameters.append(tenant_id)
            where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = db.execute(
                f"""SELECT * FROM omega_context_conflicts{where}
                    ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                    WHEN 'medium' THEN 2 ELSE 3 END, created_at DESC LIMIT ?""",
                (*parameters, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def resolve_conflict(
        self, conflict_id: str, resolution: str, status: str = "resolved",
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        if not resolution.strip() or status not in {"resolved", "dismissed"}:
            raise ValueError("resolution and a valid terminal status are required")
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE omega_context_conflicts SET status=?, resolution=?, resolved_at=? "
                "WHERE conflict_id=? AND status='open' "
                + ("AND tenant_id=?" if tenant_id is not None else ""),
                ((status, resolution.strip(), self._now(), conflict_id, tenant_id)
                 if tenant_id is not None else
                 (status, resolution.strip(), self._now(), conflict_id)),
            )
            if cursor.rowcount != 1:
                exists_sql = "SELECT 1 FROM omega_context_conflicts WHERE conflict_id=?"
                exists_params = (conflict_id,)
                if tenant_id is not None:
                    exists_sql += " AND tenant_id=?"
                    exists_params = (conflict_id, tenant_id)
                if db.execute(exists_sql, exists_params).fetchone() is None:
                    raise KeyError("Conflict not found")
                raise ValueError("Conflict is no longer open")
            row = db.execute(
                "SELECT * FROM omega_context_conflicts WHERE conflict_id=?"
                + (" AND tenant_id=?" if tenant_id is not None else ""),
                ((conflict_id, tenant_id) if tenant_id is not None else (conflict_id,))
            ).fetchone()
        return dict(row)

    def summary(self) -> dict[str, int]:
        with self._connect() as db:
            decisions = db.execute("SELECT COUNT(*) FROM omega_context_decisions").fetchone()[0]
            relations = db.execute("SELECT COUNT(*) FROM omega_module_relations").fetchone()[0]
            reviews = db.execute("SELECT COUNT(*) FROM omega_agent_reviews").fetchone()[0]
            open_conflicts = db.execute(
                "SELECT COUNT(*) FROM omega_context_conflicts WHERE status='open'"
            ).fetchone()[0]
        return {
            "decisions": int(decisions), "module_relations": int(relations),
            "agent_reviews": int(reviews), "open_conflicts": int(open_conflicts),
        }
