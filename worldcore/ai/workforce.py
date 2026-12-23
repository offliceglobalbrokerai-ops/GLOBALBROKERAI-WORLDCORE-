"""Governed AI workforce domain: specialist registry, bounded planning and approval records.

This module deliberately plans and records work separately from execution. It does
not grant tools, perform external side effects, or provide an OS sandbox.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class WorkerProfile:
    worker_id: str
    name: str
    description: str
    capabilities: tuple[str, ...]
    supported_tasks: tuple[str, ...]
    status: str = "available"
    autonomy_level: str = "L0"
    version: str = "1.0.0"


WORKERS: tuple[WorkerProfile, ...] = (
    WorkerProfile("personal-assistant", "Personal Work Assistant", "Planning, organization and routine information work.", ("planning", "organization", "summarization"), ("personal", "planning", "organization")),
    WorkerProfile("research-analyst", "Research Analyst", "Research plans, source evaluation and evidence summaries.", ("research", "source-analysis", "synthesis"), ("research", "analysis", "briefing")),
    WorkerProfile("business-analyst", "Business Analyst", "Business processes, KPIs and operational analysis.", ("business-analysis", "kpi-analysis", "process-mapping"), ("business", "analysis", "operations")),
    WorkerProfile("writer", "Writer & Communications Specialist", "Drafting, editing, localization and structured documents.", ("writing", "editing", "localization"), ("writing", "communication", "documents")),
    WorkerProfile("software-developer", "Software Developer", "Code analysis, implementation proposals and documentation.", ("code-analysis", "code-generation", "documentation"), ("development", "debugging", "documentation")),
    WorkerProfile("marketing-specialist", "Marketing Specialist", "Campaign plans, content calendars and marketing analysis.", ("campaign-planning", "content", "marketing-analysis"), ("marketing", "content", "campaign")),
    WorkerProfile("sales-success", "Sales & Customer Success Specialist", "Lead research, CRM preparation and follow-up plans.", ("lead-research", "crm-drafts", "follow-up-planning"), ("sales", "customer-success", "crm")),
    WorkerProfile("customer-support", "Customer Support Specialist", "Knowledge-grounded case classification and response drafts.", ("classification", "response-drafting", "knowledge-retrieval"), ("support", "customer-service", "cases")),
    WorkerProfile("operations-coordinator", "Operations Coordinator", "Checklists, schedules and workflow preparation.", ("workflow-planning", "checklists", "scheduling"), ("operations", "workflow", "planning")),
    WorkerProfile("education-tutor", "Education Tutor", "Explanations, practice plans and learning support.", ("teaching", "practice-design", "feedback"), ("education", "learning", "tutoring")),
    WorkerProfile("data-analyst", "Data Analyst", "Data validation, descriptive analysis and reporting.", ("data-validation", "descriptive-analysis", "reporting"), ("data", "analytics", "reporting")),
    WorkerProfile("creative-product", "Creative Product Specialist", "Product concepts, design briefs and production plans.", ("ideation", "product-briefs", "design-specification"), ("product", "creative", "design")),
)

WORKFORCE_DAILY_REQUEST_LIMIT = 30
WORKFORCE_ACTIVE_REQUEST_LIMIT = 5
ALLOWED_TASK_TYPES = frozenset({
    "personal", "planning", "organization", "research", "analysis", "briefing",
    "business", "operations", "writing", "communication", "documents",
    "development", "debugging", "documentation", "marketing", "content",
    "campaign", "sales", "customer-success", "crm", "support",
    "customer-service", "cases", "education", "learning", "tutoring",
    "data", "analytics", "reporting", "workflow", "product", "creative", "design",
})

SIDE_EFFECT_ACTIONS = frozenset({
    "send_message", "publish", "purchase", "payment", "transfer", "delete",
    "external_change", "account_change", "legal_submission", "deployment",
})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class WorkforceStore:
    """SQLite persistence for bounded workforce requests and human decisions."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workforce_requests (
                    request_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    tenant_id TEXT,
                    objective TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    worker_ids TEXT NOT NULL,
                    plan TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    result TEXT,
                    error_code TEXT,
                    current_step INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_workforce_owner_created
                ON workforce_requests(owner_id, created_at DESC)
            """)
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(workforce_requests)").fetchall()}
            if "current_step" not in columns:
                connection.execute("ALTER TABLE workforce_requests ADD COLUMN current_step INTEGER NOT NULL DEFAULT 0")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS workforce_approvals (
                    approval_id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES workforce_requests(request_id),
                    requested_by TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    decided_by TEXT,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    decided_at TEXT
                )
            """)

    @staticmethod
    def _request(row: sqlite3.Row) -> dict[str, Any]:
        value = dict(row)
        value["worker_ids"] = json.loads(value["worker_ids"])
        value["plan"] = json.loads(value["plan"])
        return value

    def create_request(
        self, *, owner_id: str, objective: str, task_type: str,
        worker_ids: list[str], plan: list[dict[str, str]], provider: str,
        model: str, action_type: str = "draft", tenant_id: str | None = None,
    ) -> dict[str, Any]:
        if not owner_id.strip() or not objective.strip():
            raise ValueError("Owner and objective are required")
        if action_type not in SIDE_EFFECT_ACTIONS and action_type not in {"draft", "read_only", "analysis"}:
            raise ValueError("Unsupported action type")
        now = _now()
        request_id = str(uuid4())
        status = "awaiting_approval" if action_type in SIDE_EFFECT_ACTIONS else "planned"
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            daily_count = connection.execute(
                "SELECT COUNT(*) FROM workforce_requests WHERE owner_id = ? AND created_at >= ?",
                (owner_id, day_start),
            ).fetchone()[0]
            active_count = connection.execute(
                "SELECT COUNT(*) FROM workforce_requests WHERE owner_id = ? AND status IN ('planned', 'awaiting_approval', 'approved', 'running', 'cancel_requested')",
                (owner_id,),
            ).fetchone()[0]
            if daily_count >= WORKFORCE_DAILY_REQUEST_LIMIT:
                raise ValueError("Daily workforce request limit reached")
            if active_count >= WORKFORCE_ACTIVE_REQUEST_LIMIT:
                raise ValueError("Active workforce request limit reached")
            connection.execute(
                """INSERT INTO workforce_requests
                (request_id, owner_id, tenant_id, objective, task_type, worker_ids,
                 plan, provider, model, action_type, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (request_id, owner_id, tenant_id, objective, task_type, _json(worker_ids),
                 _json(plan), provider, model, action_type, status, now, now),
            )
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
        return self._request(row)

    def get_request(self, request_id: str, *, owner_id: str, tenant_id: str | None = None) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                row = connection.execute(
                    "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ? AND tenant_id IS NULL",
                    (request_id, owner_id),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ? AND tenant_id = ?",
                    (request_id, owner_id, tenant_id),
                ).fetchone()
        return self._request(row) if row else None

    def recover_stale_requests(self, *, stale_after_seconds: int = 900) -> dict[str, int]:
        """Mark abandoned executions after a conservative timeout when the queue is next accessed."""
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=max(60, stale_after_seconds))).isoformat()
        now = _now()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            failed = connection.execute(
                """UPDATE workforce_requests SET status = 'failed', error_code = 'execution_interrupted', updated_at = ?
                WHERE status = 'running' AND updated_at < ?""",
                (now, cutoff),
            ).rowcount
            cancelled = connection.execute(
                """UPDATE workforce_requests SET status = 'cancelled', updated_at = ?
                WHERE status = 'cancel_requested' AND updated_at < ?""",
                (now, cutoff),
            ).rowcount
        return {"failed": failed, "cancelled": cancelled}
    def list_requests(self, *, owner_id: str, limit: int = 50, tenant_id: str | None = None) -> list[dict[str, Any]]:
        self.recover_stale_requests()
        with self._lock, self._connect() as connection:
            if tenant_id is None:
                rows = connection.execute(
                    "SELECT * FROM workforce_requests WHERE owner_id = ? AND tenant_id IS NULL ORDER BY created_at DESC LIMIT ?",
                    (owner_id, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM workforce_requests WHERE owner_id = ? AND tenant_id = ? ORDER BY created_at DESC LIMIT ?",
                    (owner_id, tenant_id, limit),
                ).fetchall()
        return [self._request(row) for row in rows]

    def decide(self, request_id: str, *, owner_id: str, decision: str, note: str = "") -> dict[str, Any] | None:
        if decision not in {"approved", "rejected"}:
            raise ValueError("Decision must be approved or rejected")
        now = _now()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
            if row is None or row["status"] != "awaiting_approval":
                connection.rollback()
                return None
            approval_id = str(uuid4())
            connection.execute(
                """INSERT INTO workforce_approvals
                (approval_id, request_id, requested_by, decision, decided_by, note, created_at, decided_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (approval_id, request_id, owner_id, decision, owner_id, note[:2000], now, now),
            )
            status = "approved" if decision == "approved" else "rejected"
            connection.execute(
                "UPDATE workforce_requests SET status = ?, updated_at = ? WHERE request_id = ? AND status = 'awaiting_approval'",
                (status, now, request_id),
            )
            updated = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            connection.commit()
        return self._request(updated)

    def claim(self, request_id: str, *, owner_id: str) -> dict[str, Any] | None:
        """Atomically claim a planned/approved request so concurrent runs cannot duplicate work."""
        now = _now()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE workforce_requests SET status = 'running', updated_at = ?
                WHERE request_id = ? AND owner_id = ? AND status IN ('planned', 'approved')""",
                (now, request_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
        return self._request(row)

    def update_progress(self, request_id: str, *, owner_id: str, current_step: int) -> dict[str, Any] | None:
        if current_step < 0 or current_step > 4:
            raise ValueError("Current step is outside the supported workflow range")
        now = _now()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE workforce_requests SET current_step = ?, updated_at = ?
                WHERE request_id = ? AND owner_id = ? AND status = 'running'""",
                (current_step, now, request_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
        return self._request(row)

    def fail(self, request_id: str, *, owner_id: str, error_code: str) -> dict[str, Any] | None:
        now = _now()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE workforce_requests SET status = 'failed', error_code = ?, updated_at = ?
                WHERE request_id = ? AND owner_id = ? AND status = 'running'""",
                (error_code[:80], now, request_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
        return self._request(row)

    def request_cancel(self, request_id: str, *, owner_id: str) -> dict[str, Any] | None:
        """Cancel pending work or request cooperative cancellation between model calls."""
        now = _now()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
            if row is None or row["status"] not in {"planned", "approved", "awaiting_approval", "running"}:
                connection.rollback()
                return None
            status = "cancel_requested" if row["status"] == "running" else "cancelled"
            connection.execute(
                "UPDATE workforce_requests SET status = ?, updated_at = ? WHERE request_id = ? AND owner_id = ?",
                (status, now, request_id, owner_id),
            )
            updated = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
            connection.commit()
        return self._request(updated)

    def mark_cancelled(self, request_id: str, *, owner_id: str) -> dict[str, Any] | None:
        now = _now()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE workforce_requests SET status = 'cancelled', updated_at = ?
                WHERE request_id = ? AND owner_id = ? AND status = 'cancel_requested'""",
                (now, request_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ? AND owner_id = ?",
                (request_id, owner_id),
            ).fetchone()
        return self._request(row)

    def complete(self, request_id: str, *, owner_id: str, result: str) -> dict[str, Any] | None:
        now = _now()
        with self._lock, self._connect() as connection:
            cursor = connection.execute(
                """UPDATE workforce_requests SET status = 'succeeded', result = ?, updated_at = ?
                WHERE request_id = ? AND owner_id = ? AND status = 'running'""",
                (result, now, request_id, owner_id),
            )
            if cursor.rowcount != 1:
                return None
            row = connection.execute(
                "SELECT * FROM workforce_requests WHERE request_id = ?", (request_id,)
            ).fetchone()
        return self._request(row)


def list_workers() -> list[dict[str, Any]]:
    """Return the versioned-by-release built-in worker catalogue."""
    return [asdict(worker) | {"capabilities": list(worker.capabilities), "supported_tasks": list(worker.supported_tasks)} for worker in WORKERS]


def plan_work(objective: str, task_type: str, selected_worker_ids: list[str] | None = None) -> tuple[list[str], list[dict[str, str]]]:
    """Build a bounded transparent plan; it never invokes a model or tools."""
    text = objective.strip()
    if not text or len(text) > 20_000:
        raise ValueError("Objective must contain 1–20000 characters")
    normalized_task_type = task_type.strip().lower()
    if normalized_task_type not in ALLOWED_TASK_TYPES:
        raise ValueError("Unsupported workforce task type")
    known = {worker.worker_id: worker for worker in WORKERS}
    if selected_worker_ids:
        if len(selected_worker_ids) > 4 or len(set(selected_worker_ids)) != len(selected_worker_ids):
            raise ValueError("Select between one and four unique workers")
        if any(worker_id not in known for worker_id in selected_worker_ids):
            raise ValueError("Unknown worker selected")
        incompatible = [
            worker_id for worker_id in selected_worker_ids
            if normalized_task_type not in known[worker_id].supported_tasks
        ]
        if incompatible:
            raise ValueError(
                "Selected worker does not support task type: " + ", ".join(incompatible)
            )
        worker_ids = selected_worker_ids
    else:
        matches = [worker.worker_id for worker in WORKERS if normalized_task_type in worker.supported_tasks]
        worker_ids = matches[:2] or ["personal-assistant"]
    role_names = {worker.worker_id: worker.name for worker in WORKERS}
    step_specs = [
        ("scope", "Clarify scope and constraints", "Identify the requested outcome, assumptions, dependencies and boundaries."),
        ("analysis", "Specialist analysis", "Analyze the request and prepare evidence, requirements or relevant findings."),
        ("delivery", "Prepare the main deliverable", "Produce the substantive draft, solution or structured work product."),
        ("review", "Review and package result", "Review prior work, identify gaps and return a traceable deliverable."),
    ]
    steps = []
    for index, (step_id, title, description) in enumerate(step_specs):
        worker_id = worker_ids[index % len(worker_ids)]
        steps.append({
            "step_id": step_id, "title": title, "description": description,
            "worker_id": worker_id, "worker_name": role_names[worker_id],
        })
    return worker_ids, steps
