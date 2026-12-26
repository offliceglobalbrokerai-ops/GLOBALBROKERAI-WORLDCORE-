"""Durable OMEGA workflow orchestration over the explicit AgentFleet adapter.

Workflows coordinate bounded specialist tasks. They do not grant capabilities or
execute code by themselves; handlers remain explicitly registered by the host.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from worldcore.agents import AgentFleet, AGENTS
from worldcore.omega_brain import OmegaCentralBrain


class OmegaWorkflowStore:
    """SQLite persistence for workflow plans, dependency edges and step state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.database_path, timeout=10, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        with self._lock, self._db:
            self._db.execute("""CREATE TABLE IF NOT EXISTS omega_workflows (
                workflow_id TEXT PRIMARY KEY,
                objective TEXT NOT NULL,
                domain TEXT NOT NULL,
                risk_level TEXT NOT NULL,
                status TEXT NOT NULL,
                approval_required INTEGER NOT NULL,
                approved_by TEXT,
                plan_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )""")
            self._db.execute("""CREATE TABLE IF NOT EXISTS omega_workflow_steps (
                workflow_id TEXT NOT NULL,
                step_id TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                title TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                purpose TEXT NOT NULL,
                depends_on_json TEXT NOT NULL,
                contract_json TEXT NOT NULL DEFAULT '{}',
                state TEXT NOT NULL,
                task_id TEXT,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 3,
                result_json TEXT,
                error TEXT,
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                PRIMARY KEY(workflow_id, step_id),
                FOREIGN KEY(workflow_id) REFERENCES omega_workflows(workflow_id)
            )""")
            workflow_columns = {row["name"] for row in self._db.execute("PRAGMA table_info(omega_workflows)").fetchall()}
            if "tenant_id" not in workflow_columns:
                self._db.execute("ALTER TABLE omega_workflows ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'system'")
            self._db.execute("CREATE INDEX IF NOT EXISTS idx_omega_workflows_tenant_updated ON omega_workflows(tenant_id,updated_at)")
            step_columns = {row["name"] for row in self._db.execute("PRAGMA table_info(omega_workflow_steps)").fetchall()}
            if "contract_json" not in step_columns:
                self._db.execute("ALTER TABLE omega_workflow_steps ADD COLUMN contract_json TEXT NOT NULL DEFAULT '{}'")
            self._db.execute("CREATE INDEX IF NOT EXISTS idx_omega_workflows_updated ON omega_workflows(updated_at)")
            self._db.execute("CREATE INDEX IF NOT EXISTS idx_omega_workflow_steps_state ON omega_workflow_steps(workflow_id,state,sequence)")

    @staticmethod
    def _workflow(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["approval_required"] = bool(item["approval_required"])
        item["plan"] = json.loads(item.pop("plan_json"))
        return item

    @staticmethod
    def _step(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["depends_on"] = json.loads(item.pop("depends_on_json"))
        contract = json.loads(item.pop("contract_json"))
        if not contract:
            contract = {
                "contract_version": "legacy",
                "agent_id": item["agent_id"],
                "agent_name": item["agent_id"],
                "mission": item["purpose"],
                "role_instructions": "",
                "deliverables": [],
                "acceptance_criteria": [],
                "dependencies": item["depends_on"],
                "max_attempts": item["max_attempts"],
                "kernel_capabilities_granted": [],
                "requires_operator_review": item["agent_id"] == "agent-40",
            }
        item["contract"] = contract
        item["result"] = json.loads(item.pop("result_json")) if item.get("result_json") else None
        item.pop("result_json", None)
        return item

    def create(self, workflow: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
        with self._lock, self._db:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute(
                """INSERT INTO omega_workflows
                (workflow_id,objective,domain,risk_level,status,approval_required,plan_json,tenant_id)
                VALUES (?,?,?,?,?,?,?,?)""",
                (workflow["workflow_id"], workflow["objective"], workflow["domain"],
                 workflow["risk_level"], workflow["status"], int(workflow["approval_required"]),
                 json.dumps(workflow["plan"], ensure_ascii=False, sort_keys=True),
                 workflow.get("tenant_id", "system")),
            )
            for step in steps:
                self._db.execute(
                    """INSERT INTO omega_workflow_steps
                    (workflow_id,step_id,sequence,title,agent_id,purpose,depends_on_json,contract_json,state,max_attempts)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (workflow["workflow_id"], step["step_id"], step["sequence"], step["title"],
                     step["agent_id"], step["purpose"],
                     json.dumps(step["depends_on"]),
                     json.dumps(step["contract"], ensure_ascii=False, sort_keys=True),
                     step["state"], step["max_attempts"]),
                )
        return self.get(workflow["workflow_id"])

    def get(self, workflow_id: str, tenant_id: str | None = None) -> dict[str, Any] | None:
        with self._lock:
            if tenant_id is None:
                row = self._db.execute("SELECT * FROM omega_workflows WHERE workflow_id=?", (workflow_id,)).fetchone()
            else:
                row = self._db.execute(
                    "SELECT * FROM omega_workflows WHERE workflow_id=? AND tenant_id=?",
                    (workflow_id, tenant_id),
                ).fetchone()
            if row is None:
                return None
            steps = self._db.execute(
                "SELECT * FROM omega_workflow_steps WHERE workflow_id=? ORDER BY sequence",
                (workflow_id,),
            ).fetchall()
        result = self._workflow(row)
        result["steps"] = [self._step(step) for step in steps]
        return result

    def list(self, limit: int = 100, tenant_id: str | None = None) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock:
            if tenant_id is None:
                rows = self._db.execute(
                    "SELECT * FROM omega_workflows ORDER BY updated_at DESC,workflow_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self._db.execute(
                    "SELECT * FROM omega_workflows WHERE tenant_id=? ORDER BY updated_at DESC,workflow_id DESC LIMIT ?",
                    (tenant_id, limit),
                ).fetchall()
        return [self.get(row["workflow_id"], tenant_id=tenant_id) for row in rows]

    def set_workflow(
        self, workflow_id: str, status: str, approved_by: str | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        statement = """UPDATE omega_workflows SET status=?,approved_by=COALESCE(?,approved_by),
            updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE workflow_id=?"""
        parameters: tuple[Any, ...] = (status, approved_by, workflow_id)
        if tenant_id is not None:
            statement += " AND tenant_id=?"
            parameters += (tenant_id,)
        with self._lock, self._db:
            cursor = self._db.execute(statement, parameters)
            if cursor.rowcount != 1:
                raise KeyError("Workflow not found")
        return self.get(workflow_id, tenant_id=tenant_id)

    def set_step(
        self, workflow_id: str, step_id: str, state: str, *,
        task_id: str | None = None, attempts: int | None = None,
        result: Any = None, error: str | None = None,
        clear_task: bool = False, tenant_id: str | None = None,
    ) -> dict[str, Any]:
        encoded = json.dumps(result, ensure_ascii=False, sort_keys=True) if result is not None else None
        statement = """UPDATE omega_workflow_steps SET state=?,
            task_id=CASE WHEN ? THEN NULL ELSE COALESCE(?,task_id) END,
            attempts=COALESCE(?,attempts),
            result_json=CASE WHEN ? THEN ? ELSE result_json END,
            error=?, updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
            WHERE workflow_id=? AND step_id=?"""
        parameters: tuple[Any, ...] = (
            state, int(clear_task), task_id, attempts, int(result is not None),
            encoded, error, workflow_id, step_id,
        )
        if tenant_id is not None:
            statement += """ AND EXISTS (
                SELECT 1 FROM omega_workflows
                WHERE omega_workflows.workflow_id=omega_workflow_steps.workflow_id
                AND omega_workflows.tenant_id=?
            )"""
            parameters += (tenant_id,)
        with self._lock, self._db:
            cursor = self._db.execute(statement, parameters)
            if cursor.rowcount != 1:
                raise KeyError("Workflow step not found")
        workflow = self.get(workflow_id, tenant_id=tenant_id)
        return next(step for step in workflow["steps"] if step["step_id"] == step_id)


class OmegaCoordinationEngine:
    """Coordinates approval, dependency scheduling, retries and result reconciliation."""

    def __init__(self, brain: OmegaCentralBrain, fleet: AgentFleet, context,
                 database_path: str | Path, audit_callback) -> None:
        self.brain = brain
        self.fleet = fleet
        self.context = context
        path = str(database_path)
        workflow_path = ":memory:" if path == ":memory:" else f"{path}.workflows.sqlite3"
        self.store = OmegaWorkflowStore(workflow_path)
        self._audit = audit_callback

    def create_workflow(self, objective: str, max_attempts: int = 3, tenant_id: str = "system") -> dict[str, Any]:
        if not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts must be between 1 and 5")
        if not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128:
            raise ValueError("tenant_id must contain 1 to 128 characters")
        plan = self.brain.plan(objective).to_dict()
        workflow_id = str(uuid4())
        status = "awaiting_approval" if plan["approval_required"] else "queued"
        steps = []
        previous: list[str] = []
        agent_specs = {agent.agent_id: agent for agent in AGENTS}
        for index, step in enumerate(plan["steps"]):
            dependencies = list(step.get("depends_on", previous))
            if any(dependency not in {item["step_id"] for item in plan["steps"]} for dependency in dependencies):
                raise ValueError("Plan contains an unknown step dependency")
            agent = agent_specs.get(step["owner_agent_id"])
            if agent is None:
                raise ValueError("Plan references an unknown agent")
            contract = {
                "contract_version": "1.0",
                "agent_id": agent.agent_id,
                "agent_name": agent.name,
                "mission": agent.mission,
                "role_instructions": agent.instructions,
                "deliverables": ["findings", "evidence", "unresolved_risks", "recommended_next_step"],
                "acceptance_criteria": [
                    "Stay within the assigned specialist domain",
                    "Separate verified evidence from assumptions",
                    "State unknowns and unresolved risks explicitly",
                    "Do not claim unperformed actions or tests",
                    "Do not request or disclose credentials",
                ],
                "dependencies": dependencies,
                "max_attempts": max_attempts,
                "kernel_capabilities_granted": [],
                "requires_operator_review": agent.agent_id == "agent-40",
            }
            steps.append({
                "step_id": step["step_id"], "sequence": index,
                "title": step["title"], "agent_id": step["owner_agent_id"],
                "purpose": step["purpose"], "depends_on": dependencies,
                "contract": contract,
                "state": "ready" if not dependencies else "blocked",
                "max_attempts": max_attempts,
            })
            previous = [step["step_id"]]
        workflow = {
            "workflow_id": workflow_id, "tenant_id": tenant_id.strip(),
            "objective": plan["objective"],
            "domain": plan["domain"], "risk_level": plan["risk_level"],
            "status": status, "approval_required": plan["approval_required"],
            "plan": plan,
        }
        created = self.store.create(workflow, steps)
        self._audit("omega.workflow.created", {
            "workflow_id": workflow_id, "domain": plan["domain"],
            "risk_level": plan["risk_level"], "approval_required": plan["approval_required"],
            "step_count": len(steps),
        }, "omega")
        return created

    def get_workflow(self, workflow_id: str, tenant_id: str | None = None) -> dict[str, Any]:
        workflow = self.store.get(workflow_id, tenant_id=tenant_id)
        if workflow is None:
            raise KeyError("Workflow not found")
        return workflow

    def list_workflows(self, limit: int = 100, tenant_id: str | None = None) -> list[dict[str, Any]]:
        return self.store.list(limit, tenant_id=tenant_id)

    def approve_workflow(
        self, workflow_id: str, approved_by: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        if not approved_by.strip() or len(approved_by) > 128:
            raise ValueError("approved_by must contain 1 to 128 characters")
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        if workflow["status"] != "awaiting_approval":
            raise ValueError("Workflow is not awaiting approval")
        updated = self.store.set_workflow(workflow_id, "queued", approved_by.strip(), tenant_id=tenant_id)
        self._audit("omega.workflow.approved", {"workflow_id": workflow_id}, approved_by.strip())
        return updated

    async def dispatch_ready(
        self, workflow_id: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        if workflow["status"] in {"awaiting_approval", "paused_conflict", "cancelled", "completed"}:
            raise ValueError(f"Workflow cannot dispatch from state {workflow['status']}")
        workflow = self.reconcile(workflow_id, tenant_id=task_tenant_id)
        for step in workflow["steps"]:
            if step["state"] not in {"ready", "queued", "blocked"}:
                continue
            dependency_map = {item["step_id"]: item for item in workflow["steps"]}
            if any(dependency_map[dep]["state"] != "succeeded" for dep in step["depends_on"]):
                self.store.set_step(workflow_id, step["step_id"], "blocked", tenant_id=task_tenant_id)
                continue
            if step["state"] == "blocked":
                self.store.set_step(workflow_id, step["step_id"], "ready", tenant_id=task_tenant_id)
            task_id = step["task_id"] or f"{workflow_id}:{step['step_id']}"
            prior_results = {}
            for dependency_id in step["depends_on"]:
                dependency_result = dependency_map[dependency_id]["result"]
                encoded_result = json.dumps(dependency_result, ensure_ascii=False, sort_keys=True)
                prior_results[dependency_id] = (
                    dependency_result if len(encoded_result) <= 6000
                    else {"truncated": True, "preview": encoded_result[:6000]}
                )
            task_objective = json.dumps({
                "workflow_objective": workflow["objective"],
                "step_title": step["title"],
                "step_purpose": step["purpose"],
                "agent_contract": step["contract"],
                "dependency_results": prior_results,
                "revision_feedback": step.get("error"),
                "instruction": "Return a structured result with findings, evidence, and unresolved risks. Do not execute unauthorized actions.",
            }, ensure_ascii=False, sort_keys=True)
            existing = self.fleet.store.get_task(
                task_id, tenant_id=task_tenant_id
            )
            if existing is None:
                await self.fleet.submit(
                    task_id, step["agent_id"], task_objective,
                    tenant_id=task_tenant_id,
                )
                attempts = max(1, step["attempts"])
            elif existing["state"] in {"cancelled", "succeeded"}:
                attempts = step["attempts"] + 1
                if attempts > step["max_attempts"]:
                    self.store.set_step(workflow_id, step["step_id"], "failed", error="Step retry limit reached after terminal task", tenant_id=task_tenant_id)
                    continue
                task_id = f"{workflow_id}:{step['step_id']}:attempt:{attempts}"
                retry_existing = self.fleet.store.get_task(
                    task_id, tenant_id=task_tenant_id
                )
                if retry_existing is None:
                    await self.fleet.submit(
                        task_id, step["agent_id"], task_objective,
                        tenant_id=task_tenant_id,
                    )
                elif retry_existing["state"] == "failed":
                    self.fleet.store.retry_task(
                        task_id, tenant_id=task_tenant_id
                    )
                elif retry_existing["state"] not in {"queued", "running", "succeeded"}:
                    continue
            elif existing["state"] == "queued":
                attempts = max(1, step["attempts"])
            else:
                continue
            self.store.set_step(workflow_id, step["step_id"], "dispatched",
                                task_id=task_id, attempts=attempts, error=None, tenant_id=task_tenant_id)
            self._audit("omega.workflow.step.dispatched", {
                "workflow_id": workflow_id, "step_id": step["step_id"],
                "task_id": task_id, "agent_id": step["agent_id"], "attempt": attempts,
            }, "omega")
        return self.reconcile(workflow_id, tenant_id=task_tenant_id)

    def reconcile(
        self, workflow_id: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        if workflow["status"] in {"awaiting_approval", "cancelled"}:
            return workflow
        for step in workflow["steps"]:
            if not step["task_id"] or step["state"] in {"succeeded", "cancelled"}:
                continue
            task = self.fleet.store.get_task(
                step["task_id"], tenant_id=task_tenant_id
            )
            if task is None:
                continue
            if task["state"] == "running" and step["state"] != "running":
                self.store.set_step(workflow_id, step["step_id"], "running", tenant_id=task_tenant_id)
                self._audit("omega.workflow.step.started", {
                    "workflow_id": workflow_id, "step_id": step["step_id"],
                    "task_id": step["task_id"], "agent_id": step["agent_id"],
                }, "agent-fleet")
            elif task["state"] == "succeeded" and step["state"] not in {"succeeded", "review_pending"}:
                next_state = "review_pending" if step["agent_id"] == "agent-40" else "succeeded"
                self.store.set_step(workflow_id, step["step_id"], next_state,
                                    result=task.get("result"), error=None, tenant_id=task_tenant_id)
                self._audit(
                    "omega.workflow.step.review_pending" if next_state == "review_pending"
                    else "omega.workflow.step.succeeded",
                    {"workflow_id": workflow_id, "step_id": step["step_id"],
                     "task_id": step["task_id"], "agent_id": step["agent_id"],
                     "result_present": task.get("result") is not None},
                    "agent-fleet",
                )
                if next_state == "review_pending":
                    review_result = task.get("result")
                    if isinstance(review_result, dict):
                        review_findings = str(
                            review_result.get("text") or review_result.get("findings") or
                            json.dumps(review_result, ensure_ascii=False, sort_keys=True)
                        )[:5000]
                    else:
                        review_findings = str(review_result or "Auditor task returned no findings.")[:5000]
                    self.context.record_agent_review(
                        step["task_id"], step["agent_id"], "pending",
                        findings=review_findings,
                        evidence=[{"kind": "agent_result", "task_id": step["task_id"]}],
                        reviewer="agent-40",
                    )
            elif task["state"] in {"failed", "cancelled"} and step["state"] != task["state"]:
                self.store.set_step(workflow_id, step["step_id"], task["state"],
                                    error=task.get("error"), tenant_id=task_tenant_id)
                self._audit(f"omega.workflow.step.{task['state']}", {
                    "workflow_id": workflow_id, "step_id": step["step_id"],
                    "task_id": step["task_id"], "agent_id": step["agent_id"],
                    "error": task.get("error"),
                }, "agent-fleet")
        workflow = self.get_workflow(workflow_id, tenant_id=task_tenant_id)
        if workflow["status"] == "paused_conflict":
            return workflow
        states = {step["state"] for step in workflow["steps"]}
        if states and states <= {"succeeded"}:
            target = "completed"
        elif "failed" in states:
            target = "failed"
        elif "review_pending" in states:
            target = "review_pending"
        elif "running" in states or "dispatched" in states:
            target = "running"
        elif "queued" in states or "ready" in states or "blocked" in states:
            target = "queued"
        else:
            target = workflow["status"]
        if target != workflow["status"]:
            workflow = self.store.set_workflow(workflow_id, target, tenant_id=task_tenant_id)
        return workflow

    def review_step(
        self, workflow_id: str, step_id: str, outcome: str,
        findings: str, reviewer: str, tenant_id: str | None = None,
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        step = next((item for item in workflow["steps"] if item["step_id"] == step_id), None)
        if step is None:
            raise KeyError("Workflow step not found")
        if step["agent_id"] != "agent-40" or step["state"] != "review_pending" or not step["task_id"]:
            raise ValueError("Only a completed independent-auditor step can be reviewed")
        if outcome not in {"accepted", "rejected", "needs_revision"}:
            raise ValueError("Unsupported workflow review outcome")
        task = self.fleet.store.get_task(
            step["task_id"], tenant_id=task_tenant_id
        )
        if task is None or task["state"] != "succeeded":
            raise ValueError("Independent review task has no successful result")
        evidence = [{"kind": "agent_result", "task_id": step["task_id"]}]
        review = self.context.record_agent_review(
            step["task_id"], step["agent_id"], outcome, findings, evidence, reviewer
        )
        self._audit("omega.workflow.step.reviewed", {
            "workflow_id": workflow_id, "step_id": step_id,
            "task_id": step["task_id"], "outcome": outcome,
            "review_id": review["review_id"],
        }, reviewer)
        if outcome == "accepted":
            self.store.set_step(
                workflow_id, step_id, "succeeded",
                result=task.get("result"), error=None, tenant_id=task_tenant_id,
            )
            return self.reconcile(workflow_id, tenant_id=task_tenant_id)
        self.store.set_step(
            workflow_id, step_id, "blocked",
            clear_task=True,
            error=findings.strip() or "Independent auditor requested revision",
            tenant_id=task_tenant_id,
        )
        return self.pause_for_conflict(
            workflow_id,
            findings.strip() or "Independent auditor requested revision",
            "high" if outcome == "rejected" else "medium",
            tenant_id=task_tenant_id,
        )

    def retry_step(
        self, workflow_id: str, step_id: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        if workflow["status"] in {"cancelled", "paused_conflict", "awaiting_approval"}:
            raise ValueError("Workflow is not eligible for retry")
        step = next((item for item in workflow["steps"] if item["step_id"] == step_id), None)
        if step is None:
            raise KeyError("Workflow step not found")
        if step["state"] != "failed" or not step["task_id"]:
            raise ValueError("Only a failed step can be retried")
        if step["attempts"] >= step["max_attempts"]:
            raise ValueError("Step retry limit reached")
        task = self.fleet.store.get_task(
            step["task_id"], tenant_id=task_tenant_id
        )
        if task is None:
            raise KeyError("Agent task not found")
        if task["state"] == "failed":
            task = self.fleet.store.retry_task(
                step["task_id"], tenant_id=task_tenant_id
            )
        elif task["state"] not in {"queued", "running"}:
            raise ValueError("Agent task is not eligible for retry")
        next_attempt = max(step["attempts"] + 1, int(task.get("attempt_count", 0)) + 1)
        self.store.set_step(workflow_id, step_id, "dispatched",
                            attempts=next_attempt, error=None, tenant_id=task_tenant_id)
        self.store.set_workflow(workflow_id, "queued", tenant_id=task_tenant_id)
        self._audit("omega.workflow.step.retried", {
            "workflow_id": workflow_id, "step_id": step_id,
            "attempt": next_attempt,
        }, "omega")
        return self.reconcile(workflow_id, tenant_id=task_tenant_id)

    def pause_for_conflict(
        self, workflow_id: str, description: str,
        severity: str = "high", tenant_id: str | None = None,
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        if workflow["status"] in {"completed", "cancelled", "awaiting_approval"}:
            raise ValueError("Workflow cannot be paused in its current state")
        existing_conflicts = self.context.list_conflicts("open", 500)
        conflict = next(
            (item for item in existing_conflicts if item.get("source_id") == workflow_id),
            None,
        )
        if conflict is None:
            conflict = self.context.create_conflict(
                subject=f"workflow:{workflow_id}",
                description=description,
                severity=severity,
                source_type="agent_workflow",
                source_id=workflow_id,
            )
        self.store.set_workflow(workflow_id, "paused_conflict", tenant_id=task_tenant_id)
        for step in workflow["steps"]:
            if step["task_id"]:
                self.fleet.store.request_cancel(
                    step["task_id"], tenant_id=task_tenant_id
                )
            if step["state"] in {"ready", "queued", "dispatched"}:
                self.store.set_step(workflow_id, step["step_id"], "blocked", tenant_id=task_tenant_id)
        self._audit("omega.workflow.paused_for_conflict", {
            "workflow_id": workflow_id, "conflict_id": conflict["conflict_id"],
            "severity": severity, "description": description,
        }, "omega")
        paused = self.get_workflow(workflow_id, tenant_id=task_tenant_id)
        paused["pause_conflict"] = conflict
        return paused

    def resume_workflow(
        self, workflow_id: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        self.reconcile(workflow_id, tenant_id=tenant_id)
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        if workflow["status"] != "paused_conflict":
            raise ValueError("Workflow is not paused for a conflict")
        open_conflicts = self.context.list_conflicts("open", 500)
        if any(item.get("source_id") == workflow_id for item in open_conflicts):
            raise ValueError("Resolve the workflow conflict before resuming")
        if any(step["state"] == "running" for step in workflow["steps"]):
            raise ValueError("A running agent task must finish or be cancelled before resume")
        for step in workflow["steps"]:
            if step["state"] in {"blocked", "cancelled"}:
                dependency_states = {item["step_id"]: item["state"] for item in workflow["steps"]}
                if all(dependency_states.get(dep) == "succeeded" for dep in step["depends_on"]):
                    self.store.set_step(
                        workflow_id, step["step_id"], "ready",
                        clear_task=step["state"] == "cancelled",
                        error=step.get("error"), tenant_id=task_tenant_id,
                    )
        updated = self.store.set_workflow(workflow_id, "queued", tenant_id=task_tenant_id)
        self._audit("omega.workflow.resumed", {"workflow_id": workflow_id}, "omega")
        return updated

    def cancel_workflow(
        self, workflow_id: str, tenant_id: str | None = None
    ) -> dict[str, Any]:
        workflow = self.get_workflow(workflow_id, tenant_id=tenant_id)
        task_tenant_id = str(workflow["tenant_id"])
        if workflow["status"] in {"completed", "cancelled"}:
            raise ValueError("Workflow is already terminal")
        for step in workflow["steps"]:
            if step["task_id"]:
                self.fleet.store.request_cancel(
                    step["task_id"], tenant_id=task_tenant_id
                )
            if step["state"] not in {"succeeded", "failed", "cancelled"}:
                self.store.set_step(workflow_id, step["step_id"], "cancelled",
                                    error="Cancelled by operator", tenant_id=task_tenant_id)
        updated = self.store.set_workflow(workflow_id, "cancelled", tenant_id=task_tenant_id)
        self._audit("omega.workflow.cancelled", {"workflow_id": workflow_id}, "operator")
        return updated

    def status(self, tenant_id: str | None = None) -> dict[str, Any]:
        workflows = self.store.list(500, tenant_id=tenant_id)
        counts: dict[str, int] = {}
        for workflow in workflows:
            counts[workflow["status"]] = counts.get(workflow["status"], 0) + 1
        return {
            "workflow_count": len(workflows),
            "status_counts": counts,
            "max_step_attempts": 5,
            "execution_mode": "durable_dependency_scheduler_explicit_agent_handlers",
            "configured_handler_count": self.fleet.status(
                tenant_id=tenant_id
            )["configured_handler_count"],
            "automatic_execution": False,
        }
