"""OMEGA local control plane for the AI task workforce.

OMEGA is the explicit lifecycle authority for the local worker fleet. It does
not choose providers, execute arbitrary tools, or start background work during
application construction.
"""
from __future__ import annotations

from threading import RLock
from typing import Any
import json
import re
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.supervisor import TaskWorkerSupervisor
from worldcore.ai.worker import TaskWorker
from worldcore.ai.workforce import WORKERS


class OMEGAControlPlane:
    """Coordinate worker lifecycle and expose a privacy-safe operational view."""

    def __init__(
        self,
        worker: TaskWorker,
        orchestrator: AIOrchestrator,
        *,
        workers: int = 1,
        poll_interval: float = 2.0,
        agent_registry_path: str | Path = ":memory:",
    ) -> None:
        self._orchestrator = orchestrator
        self._supervisor = TaskWorkerSupervisor(
            worker, workers=workers, poll_interval=poll_interval
        )
        self._lock = RLock()
        self._kernel: Any | None = None
        self._decision_service: Any | None = None
        self._agent_registry_path = str(agent_registry_path)
        self._initialize_agent_registry()
        self._initialize_coordination_store()

    def _initialize_agent_registry(self) -> None:
        """Create a durable, declarative agent registry and seed known workforce profiles."""
        if self._agent_registry_path != ":memory:":
            Path(self._agent_registry_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS omega_agents (
                    agent_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    capabilities_json TEXT NOT NULL,
                    supported_tasks_json TEXT NOT NULL,
                    autonomy_level TEXT NOT NULL,
                    version TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL DEFAULT 'operator',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            for profile in WORKERS:
                connection.execute(
                    """INSERT OR IGNORE INTO omega_agents
                    (agent_id,name,description,capabilities_json,supported_tasks_json,
                     autonomy_level,version,enabled,source)
                    VALUES(?,?,?,?,?,?,?,1,'builtin')""",
                    (profile.worker_id, profile.name, profile.description,
                     json.dumps(list(profile.capabilities)),
                     json.dumps(list(profile.supported_tasks)),
                     profile.autonomy_level, profile.version),
                )

    def agent_inventory(self) -> dict[str, Any]:
        """Return persisted agent identities and declared capabilities, never execute them."""
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM omega_agents ORDER BY agent_id"
            ).fetchall()
        agents = [{
            "agent_id": row["agent_id"], "name": row["name"],
            "description": row["description"],
            "capabilities": json.loads(row["capabilities_json"]),
            "supported_tasks": json.loads(row["supported_tasks_json"]),
            "autonomy_level": row["autonomy_level"], "version": row["version"],
            "state": "enabled" if row["enabled"] else "disabled",
            "source": row["source"],
        } for row in rows]
        return {
            "authority": "OMEGA", "status": "available",
            "count": len(agents),
            "state_counts": {
                "enabled": sum(a["state"] == "enabled" for a in agents),
                "disabled": sum(a["state"] == "disabled" for a in agents),
            },
            "agents": agents,
        }

    def register_agent(
        self, agent_id: str, name: str, description: str,
        capabilities: list[str], supported_tasks: list[str],
        autonomy_level: str = "L0", version: str = "1.0.0",
    ) -> dict[str, Any]:
        """Persist a declarative agent profile; registration grants no execution rights."""
        token = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
        if not isinstance(agent_id, str) or not token.fullmatch(agent_id):
            raise ValueError("agent_id must be a lowercase canonical identifier")
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise ValueError("agent name is required and limited to 120 characters")
        if not isinstance(description, str) or len(description) > 1000:
            raise ValueError("agent description exceeds 1000 characters")
        if autonomy_level not in {"L0", "L1", "L2"}:
            raise ValueError("autonomy_level must be L0, L1 or L2")
        if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("version must use semantic major.minor.patch form")
        for field_name, values in (("capabilities", capabilities), ("supported_tasks", supported_tasks)):
            if not isinstance(values, list) or not 1 <= len(values) <= 32:
                raise ValueError(f"{field_name} must contain 1-32 entries")
            if any(not isinstance(v, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", v) for v in values):
                raise ValueError(f"{field_name} contains an invalid identifier")
            if len(set(values)) != len(values):
                raise ValueError(f"{field_name} entries must be unique")
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            connection.execute(
                """INSERT INTO omega_agents
                (agent_id,name,description,capabilities_json,supported_tasks_json,
                 autonomy_level,version,enabled,source)
                VALUES(?,?,?,?,?,?,?,1,'operator')""",
                (agent_id, name.strip(), description, json.dumps(capabilities),
                 json.dumps(supported_tasks), autonomy_level, version),
            )
        return next(a for a in self.agent_inventory()["agents"] if a["agent_id"] == agent_id)

    def set_agent_enabled(self, agent_id: str, enabled: bool) -> dict[str, Any]:
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be boolean")
        with sqlite3.connect(self._agent_registry_path, timeout=10) as connection:
            cursor = connection.execute(
                "UPDATE omega_agents SET enabled=? WHERE agent_id=?",
                (int(enabled), agent_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(agent_id)
        return next(a for a in self.agent_inventory()["agents"] if a["agent_id"] == agent_id)

    def _coordination_connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._agent_registry_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize_coordination_store(self) -> None:
        with self._coordination_connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS omega_commands (
                    command_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE,
                    command_type TEXT NOT NULL, requested_by TEXT NOT NULL,
                    payload_json TEXT NOT NULL, status TEXT NOT NULL,
                    result_json TEXT, error_code TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_omega_commands_status
                    ON omega_commands(status, created_at);
                CREATE TABLE IF NOT EXISTS omega_agent_tasks (
                    task_id TEXT PRIMARY KEY, objective TEXT NOT NULL,
                    task_type TEXT NOT NULL, priority INTEGER NOT NULL,
                    agent_ids_json TEXT NOT NULL, plan_json TEXT NOT NULL,
                    status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    lease_owner TEXT, lease_until TEXT, result_json TEXT,
                    review_state TEXT, review_note TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_omega_agent_tasks_queue
                    ON omega_agent_tasks(status, priority DESC, created_at);
                CREATE TABLE IF NOT EXISTS omega_approvals (
                    approval_id TEXT PRIMARY KEY, command_id TEXT NOT NULL UNIQUE,
                    requested_by TEXT NOT NULL, action_type TEXT NOT NULL,
                    summary TEXT NOT NULL, status TEXT NOT NULL,
                    decided_by TEXT, decision_note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL, decided_at TEXT
                );
                CREATE TABLE IF NOT EXISTS omega_recovery (
                    recovery_id TEXT PRIMARY KEY, component_id TEXT NOT NULL,
                    failure_code TEXT NOT NULL, attempt INTEGER NOT NULL,
                    max_attempts INTEGER NOT NULL, status TEXT NOT NULL,
                    next_attempt_at TEXT, last_error_code TEXT,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_omega_recovery_due
                    ON omega_recovery(status, next_attempt_at);
            """)

    @staticmethod
    def _utcnow() -> str:
        return datetime.now(timezone.utc).isoformat()

    def coordinate_agent_task(
        self, objective: str, task_type: str, priority: int = 0,
        requested_by: str = "system", max_attempts: int = 3,
    ) -> dict[str, Any]:
        """Plan and assign a task to enabled specialists; assignment never executes code."""
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 20000:
            raise ValueError("objective must contain 1-20000 characters")
        if not isinstance(task_type, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,79}", task_type):
            raise ValueError("invalid task_type")
        if isinstance(priority, bool) or not isinstance(priority, int) or not -1000 <= priority <= 1000:
            raise ValueError("priority must be between -1000 and 1000")
        if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts must be between 1 and 5")
        inventory = self.agent_inventory()["agents"]
        enabled = [a for a in inventory if a["state"] == "enabled" and task_type in a["supported_tasks"]]
        if not enabled:
            enabled = [a for a in inventory if a["state"] == "enabled" and "analysis" in a["capabilities"]]
        if not enabled:
            raise ValueError("no enabled agent supports this task")
        selected = enabled[:3]
        task_id = str(uuid4())
        now = self._utcnow()
        plan = [
            {"step": 1, "name": "scope", "owner": selected[0]["agent_id"], "objective": "Define scope, constraints and acceptance criteria."},
            {"step": 2, "name": "specialist_work", "owner": selected[min(1, len(selected)-1)]["agent_id"], "objective": "Prepare specialist analysis and proposed deliverable."},
            {"step": 3, "name": "independent_review", "owner": selected[-1]["agent_id"], "objective": "Check completeness, evidence and policy boundaries."},
        ]
        with self._coordination_connect() as connection:
            connection.execute(
                """INSERT INTO omega_agent_tasks
                (task_id,objective,task_type,priority,agent_ids_json,plan_json,status,
                 max_attempts,created_at,updated_at)
                VALUES(?,?,?,?,?,?,'queued',?,?,?)""",
                (task_id, objective.strip(), task_type, priority,
                 json.dumps([a["agent_id"] for a in selected]), json.dumps(plan),
                 max_attempts, now, now),
            )
        return {"authority":"OMEGA","task_id":task_id,"status":"queued",
                "priority":priority,"assigned_agents":[a["agent_id"] for a in selected],
                "plan":plan,"execution_started":False}

    def agent_task_queue(self) -> dict[str, Any]:
        with self._coordination_connect() as connection:
            rows = connection.execute(
                "SELECT task_id,task_type,priority,agent_ids_json,status,attempts,max_attempts,created_at,updated_at FROM omega_agent_tasks ORDER BY CASE status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END, priority DESC, created_at"
            ).fetchall()
        tasks = [dict(r) | {"agent_ids":json.loads(r["agent_ids_json"])} for r in rows]
        for task in tasks:
            task.pop("agent_ids_json", None)
        return {"authority":"OMEGA","count":len(tasks),"tasks":tasks}

    def claim_next_agent_task(self, coordinator_id: str) -> dict[str, Any] | None:
        """Atomically claim the highest-priority queued task, FIFO within equal priority."""
        if not coordinator_id or len(coordinator_id) > 120:
            raise ValueError("coordinator_id is required")
        now=datetime.now(timezone.utc)
        until=(now+timedelta(minutes=5)).isoformat()
        with self._coordination_connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row=connection.execute(
                """SELECT task_id FROM omega_agent_tasks
                   WHERE status='queued' AND attempts<max_attempts
                   ORDER BY priority DESC,created_at ASC LIMIT 1"""
            ).fetchone()
            if row is None:
                connection.commit()
                return None
            cursor=connection.execute(
                """UPDATE omega_agent_tasks SET status='running',attempts=attempts+1,
                   lease_owner=?,lease_until=?,updated_at=?
                   WHERE task_id=? AND status='queued'""",
                (coordinator_id,until,now.isoformat(),row["task_id"]),
            )
            if cursor.rowcount != 1:
                connection.rollback()
                return None
            claimed=connection.execute(
                "SELECT * FROM omega_agent_tasks WHERE task_id=?",(row["task_id"],)
            ).fetchone()
            connection.commit()
        return {"task_id":claimed["task_id"],"status":claimed["status"],
                "attempt":claimed["attempts"],"priority":claimed["priority"],
                "lease_owner":claimed["lease_owner"],"lease_until":claimed["lease_until"],
                "agent_ids":json.loads(claimed["agent_ids_json"]),
                "plan":json.loads(claimed["plan_json"])}

    def transition_command(self, command_id: str, status: str, result: dict[str, Any] | None = None,
                           error_code: str | None = None) -> dict[str, Any]:
        """Record command progress/outcome; this journal does not execute the command."""
        allowed={"running","completed","failed","cancelled"}
        if status not in allowed:
            raise ValueError("invalid command status")
        if result is not None and len(json.dumps(result,ensure_ascii=False))>50000:
            raise ValueError("command result exceeds 50KB")
        now=self._utcnow()
        with self._coordination_connect() as connection:
            cursor=connection.execute(
                """UPDATE omega_commands SET status=?,result_json=?,error_code=?,updated_at=?
                   WHERE command_id=? AND status IN ('recorded','running')""",
                (status,json.dumps(result,ensure_ascii=False) if result is not None else None,
                 (error_code or "")[:80],now,command_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(command_id)
            row=connection.execute(
                "SELECT command_id,command_type,status,error_code,updated_at FROM omega_commands WHERE command_id=?",
                (command_id,),
            ).fetchone()
        return dict(row)

    def claim_agent_task(self, task_id: str, coordinator_id: str) -> dict[str, Any]:
        if not coordinator_id or len(coordinator_id) > 120:
            raise ValueError("coordinator_id is required")
        now = datetime.now(timezone.utc)
        until = (now + timedelta(minutes=5)).isoformat()
        with self._coordination_connect() as connection:
            cursor = connection.execute(
                """UPDATE omega_agent_tasks SET status='running', attempts=attempts+1,
                   lease_owner=?, lease_until=?, updated_at=?
                   WHERE task_id=? AND status='queued' AND attempts<max_attempts""",
                (coordinator_id, until, now.isoformat(), task_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(task_id)
            row = connection.execute("SELECT * FROM omega_agent_tasks WHERE task_id=?", (task_id,)).fetchone()
        return {"task_id":row["task_id"],"status":row["status"],"attempt":row["attempts"],
                "lease_owner":row["lease_owner"],"lease_until":row["lease_until"],
                "agent_ids":json.loads(row["agent_ids_json"]),"plan":json.loads(row["plan_json"])}

    def review_agent_result(
        self, task_id: str, result: dict[str, Any], reviewer_id: str,
        decision: str, note: str = "",
    ) -> dict[str, Any]:
        if decision not in {"accepted","rework","rejected"}:
            raise ValueError("decision must be accepted, rework or rejected")
        if not isinstance(result, dict) or len(json.dumps(result, ensure_ascii=False)) > 50000:
            raise ValueError("result must be a JSON object no larger than 50KB")
        if not reviewer_id or len(reviewer_id) > 120 or len(note) > 2000:
            raise ValueError("invalid reviewer or review note")
        now = self._utcnow()
        status = "completed" if decision == "accepted" else ("queued" if decision == "rework" else "rejected")
        with self._coordination_connect() as connection:
            cursor = connection.execute(
                """UPDATE omega_agent_tasks SET result_json=?,review_state=?,review_note=?,
                   status=?,lease_owner=NULL,lease_until=NULL,updated_at=?
                   WHERE task_id=? AND status='running'""",
                (json.dumps(result,ensure_ascii=False),decision,note,status,now,task_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(task_id)
        return {"authority":"OMEGA","task_id":task_id,"status":status,
                "review":{"decision":decision,"reviewer_id":reviewer_id,"note":note}}

    def journal_command(
        self, command_type: str, requested_by: str, payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}", command_type or ""):
            raise ValueError("invalid command_type")
        if not requested_by or len(requested_by) > 160:
            raise ValueError("requested_by is required")
        encoded = json.dumps(payload,ensure_ascii=False,sort_keys=True)
        if len(encoded) > 50000:
            raise ValueError("command payload exceeds 50KB")
        if idempotency_key is not None and (not idempotency_key or len(idempotency_key)>160):
            raise ValueError("invalid idempotency_key")
        command_id = str(uuid4()); now = self._utcnow()
        with self._coordination_connect() as connection:
            if idempotency_key:
                existing = connection.execute(
                    "SELECT * FROM omega_commands WHERE idempotency_key=?",(idempotency_key,)
                ).fetchone()
                if existing:
                    return {"command_id":existing["command_id"],"status":existing["status"],
                            "duplicate":True,"payload":json.loads(existing["payload_json"])}
            connection.execute(
                """INSERT INTO omega_commands
                (command_id,idempotency_key,command_type,requested_by,payload_json,status,created_at,updated_at)
                VALUES(?,?,?,?,?,'recorded',?,?)""",
                (command_id,idempotency_key,command_type,requested_by,encoded,now,now),
            )
        return {"command_id":command_id,"status":"recorded","duplicate":False}

    def command_journal(self, limit: int = 100) -> dict[str, Any]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be 1-500")
        with self._coordination_connect() as connection:
            rows=connection.execute(
                "SELECT command_id,command_type,requested_by,status,error_code,created_at,updated_at FROM omega_commands ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return {"authority":"OMEGA","count":len(rows),"commands":[dict(r) for r in rows]}

    def request_operation_approval(
        self, action_type: str, requested_by: str, summary: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        if action_type not in {"send_message","publish","purchase","payment","transfer","delete","external_change","account_change","legal_submission","deployment"}:
            raise ValueError("operation is not classified as approval-required")
        command=self.journal_command("approval."+action_type,requested_by,{"summary":summary},idempotency_key)
        now=self._utcnow(); approval_id=str(uuid4())
        with self._coordination_connect() as connection:
            existing=connection.execute("SELECT * FROM omega_approvals WHERE command_id=?",(command["command_id"],)).fetchone()
            if existing:
                return {"approval_id":existing["approval_id"],"command_id":command["command_id"],"status":existing["status"],"duplicate":True}
            connection.execute(
                """INSERT INTO omega_approvals
                (approval_id,command_id,requested_by,action_type,summary,status,created_at)
                VALUES(?,?,?,?,?,'pending',?)""",
                (approval_id,command["command_id"],requested_by,action_type,summary[:2000],now),
            )
        return {"approval_id":approval_id,"command_id":command["command_id"],"status":"pending","execution_started":False}

    def decide_operation_approval(self, approval_id: str, decided_by: str, decision: str, note: str = "") -> dict[str, Any]:
        if decision not in {"approved","rejected"}:
            raise ValueError("decision must be approved or rejected")
        now=self._utcnow()
        with self._coordination_connect() as connection:
            cursor=connection.execute(
                """UPDATE omega_approvals SET status=?,decided_by=?,decision_note=?,decided_at=?
                   WHERE approval_id=? AND status='pending'""",
                (decision,decided_by,note[:2000],now,approval_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(approval_id)
            row=connection.execute("SELECT * FROM omega_approvals WHERE approval_id=?",(approval_id,)).fetchone()
            connection.execute(
                "UPDATE omega_commands SET status=?,updated_at=? WHERE command_id=?",
                (decision,now,row["command_id"]),
            )
        return {"approval_id":approval_id,"command_id":row["command_id"],"status":decision,
                "decided_by":decided_by,"execution_started":False}

    def approval_queue(self) -> dict[str, Any]:
        with self._coordination_connect() as connection:
            rows=connection.execute(
                "SELECT approval_id,command_id,requested_by,action_type,summary,status,created_at,decided_by,decided_at FROM omega_approvals ORDER BY created_at DESC"
            ).fetchall()
        return {"authority":"OMEGA","count":len(rows),"approvals":[dict(r) for r in rows]}

    def record_component_failure(self, component_id: str, failure_code: str, max_attempts: int = 3) -> dict[str, Any]:
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,99}",component_id or ""):
            raise ValueError("invalid component_id")
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,79}",failure_code or ""):
            raise ValueError("invalid failure_code")
        if not 1 <= max_attempts <= 5:
            raise ValueError("max_attempts must be 1-5")
        now=datetime.now(timezone.utc); recovery_id=str(uuid4())
        next_at=(now+timedelta(seconds=2)).isoformat()
        with self._coordination_connect() as connection:
            connection.execute(
                """INSERT INTO omega_recovery
                (recovery_id,component_id,failure_code,attempt,max_attempts,status,next_attempt_at,last_error_code,created_at,updated_at)
                VALUES(?,?,?,0,?,'scheduled',?,?,?,?)""",
                (recovery_id,component_id,failure_code,max_attempts,next_at,failure_code,now.isoformat(),now.isoformat()),
            )
        return {"recovery_id":recovery_id,"component_id":component_id,"status":"scheduled",
                "attempt":0,"max_attempts":max_attempts,"next_attempt_at":next_at,
                "automatic_restart":False}

    def advance_recovery(self, recovery_id: str, outcome: str, error_code: str | None = None) -> dict[str, Any]:
        if outcome not in {"recovered","retryable_failure","terminal_failure"}:
            raise ValueError("invalid recovery outcome")
        now=datetime.now(timezone.utc)
        with self._coordination_connect() as connection:
            row=connection.execute("SELECT * FROM omega_recovery WHERE recovery_id=?",(recovery_id,)).fetchone()
            if row is None: raise KeyError(recovery_id)
            attempt=row["attempt"]+1
            if outcome=="recovered": status="recovered"; next_at=None
            elif outcome=="terminal_failure" or attempt>=row["max_attempts"]: status="exhausted"; next_at=None
            else:
                status="scheduled"
                delay=min(300,2**attempt)
                next_at=(now+timedelta(seconds=delay)).isoformat()
            connection.execute(
                "UPDATE omega_recovery SET attempt=?,status=?,next_attempt_at=?,last_error_code=?,updated_at=? WHERE recovery_id=?",
                (attempt,status,next_at,(error_code or "")[:80],now.isoformat(),recovery_id),
            )
        return {"recovery_id":recovery_id,"status":status,"attempt":attempt,
                "max_attempts":row["max_attempts"],"next_attempt_at":next_at,
                "restart_executed":False}

    def operational_monitor(self) -> dict[str, Any]:
        worker_state=self._supervisor.snapshot()
        tasks=self.agent_task_queue()["tasks"]
        approvals=self.approval_queue()["approvals"]
        commands=self.command_journal(100)["commands"]
        with self._coordination_connect() as connection:
            recovery=connection.execute("SELECT status,COUNT(*) AS count FROM omega_recovery GROUP BY status").fetchall()
        orchestration_state = self._orchestrator.capacity_snapshot()
        if (worker_state["consecutive_errors"] or orchestration_state["closed"]
                or (worker_state["started"] and not worker_state["stopping"]
                    and worker_state["alive"] < worker_state["workers"])):
            worker_status = "degraded"
        elif worker_state["stopping"]:
            worker_status = "stopped" if worker_state["alive"] == 0 else "stopping"
        elif worker_state["started"]:
            worker_status = "running"
        else:
            worker_status = "ready"
        return {"authority":"OMEGA","worker_status":worker_status,
                "workers":worker_state,"agent_tasks":{"total":len(tasks),
                "queued":sum(t["status"]=="queued" for t in tasks),
                "running":sum(t["status"]=="running" for t in tasks),
                "completed":sum(t["status"]=="completed" for t in tasks)},
                "pending_approvals":sum(a["status"]=="pending" for a in approvals),
                "journaled_commands":len(commands),
                "recovery_states":{r["status"]:r["count"] for r in recovery}}

    def bind_kernel(self, kernel: Any) -> None:
        """Attach the local kernel as OMEGA's authoritative module/policy/event plane.

        Binding is explicit and does not start modules or execute their code.
        """
        required = ("registry", "events", "health", "policy")
        if any(not hasattr(kernel, name) for name in required):
            raise TypeError("kernel does not expose the required control-plane interfaces")
        with self._lock:
            if self._kernel is not None and self._kernel is not kernel:
                raise RuntimeError("OMEGA is already bound to another kernel instance")
            self._kernel = kernel

    def bind_decision_service(self, decision_service: Any) -> None:
        """Attach the durable central policy decision point; binding is inert."""
        if not callable(getattr(decision_service, "evaluate", None)):
            raise TypeError("decision service must expose evaluate(request)")
        with self._lock:
            if self._decision_service is not None and self._decision_service is not decision_service:
                raise RuntimeError("OMEGA is already bound to another decision service")
            self._decision_service = decision_service

    def evaluate_policy(self, policy_request: Any) -> dict[str, Any]:
        """Evaluate one policy request through the central fail-closed decision point."""
        with self._lock:
            service = self._decision_service
        if service is None:
            raise RuntimeError("OMEGA central decision service is not bound")
        decision = service.evaluate(policy_request, record=True)
        return {
            "authority": "OMEGA",
            "allowed": bool(decision.allowed),
            "effect": decision.effect,
            "reason": decision.reason,
            "obligations": list(decision.obligations),
            "decision_id": decision.decision_id,
        }

    def module_inventory(self) -> dict[str, Any]:
        """Return metadata-only module inventory; never imports or executes modules."""
        with self._lock:
            kernel = self._kernel
        if kernel is None:
            return {
                "authority": "OMEGA",
                "status": "unbound",
                "modules": [],
                "count": 0,
            }
        modules = kernel.registry.list_modules()
        return {
            "authority": "OMEGA",
            "status": "bound",
            "count": len(modules),
            "state_counts": {
                state: sum(item.state.value == state for item in modules)
                for state in ("registered", "enabled", "disabled")
            },
            "modules": [
                {
                    "module_id": item.module_id,
                    "version": item.version,
                    "state": item.state.value,
                    "dependencies": list(item.dependencies),
                    "dependency_constraints": dict(item.dependency_constraints),
                }
                for item in modules
            ],
            "event_subscribers": kernel.events.subscriber_count(),
        }

    def register_module(
        self,
        module_id: str,
        version: str,
        dependencies: tuple[str, ...] = (),
        dependency_constraints: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Register declarative module metadata through the single Kernel authority."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.register_module(
                module_id, version, dependencies, dependency_constraints
            )
            return self._module_record(entry)

    def unregister_module(self, module_id: str) -> dict[str, Any]:
        """Remove a disabled module only when Kernel confirms it has no dependents."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.unregister_module(module_id)
            return {
                "authority": "OMEGA",
                "module_id": entry.module_id,
                "version": entry.version,
                "state": "unregistered",
            }

    @staticmethod
    def _module_record(entry: Any) -> dict[str, Any]:
        return {
            "authority": "OMEGA",
            "module_id": entry.module_id,
            "version": entry.version,
            "state": entry.state.value,
            "dependencies": list(entry.dependencies),
            "dependency_constraints": dict(entry.dependency_constraints),
        }

    def enable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate an authorized-by-caller lifecycle transition through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.enable_module(module_id)
            return self._module_record(entry)

    def disable_module(self, module_id: str) -> dict[str, Any]:
        """Coordinate a dependency-safe module disable through Kernel."""
        with self._lock:
            if self._kernel is None:
                raise RuntimeError("OMEGA kernel authority is not bound")
            entry = self._kernel.disable_module(module_id)
            return self._module_record(entry)

    def start(self) -> dict[str, Any]:
        """Explicitly start the worker fleet; repeated starts are rejected."""
        with self._lock:
            self._supervisor.start()
            return self.snapshot()

    def stop(self, *, timeout: float = 5.0) -> dict[str, Any]:
        """Request graceful shutdown and report whether every worker exited."""
        stopped = self._supervisor.stop(timeout=timeout)
        state = self.snapshot()
        state["shutdown_complete"] = stopped
        return state

    def snapshot(self) -> dict[str, Any]:
        """Return aggregate health without prompts, results, or provider secrets."""
        workers = self._supervisor.snapshot()
        orchestration = self._orchestrator.capacity_snapshot()
        providers = self._orchestrator.available_providers()
        if (
            workers["consecutive_errors"]
            or orchestration["closed"]
            or (
                workers["started"]
                and not workers["stopping"]
                and workers["alive"] < workers["workers"]
            )
        ):
            status = "degraded"
        elif workers["stopping"]:
            status = "stopped" if workers["alive"] == 0 else "stopping"
        elif workers["started"]:
            status = "running"
        else:
            status = "ready"
        return {
            "authority": "OMEGA",
            "status": status,
            "execution_mode": "local",
            "capacity_policy": {
                "max_workers": self._supervisor.workers,
                "max_running_per_scope": (
                    getattr(self._supervisor.worker, "max_running_per_scope", 2)
                ),
                "scheduler": "durable_round_robin",
                "priority_range": [-1000, 1000],
            },
            "reliability_policy": {
                "max_attempts": getattr(self._supervisor.worker, "max_attempts", 3),
                "retry_base_seconds": getattr(
                    self._supervisor.worker, "retry_base_seconds", 2.0
                ),
                "retry_max_seconds": getattr(
                    self._supervisor.worker, "retry_max_seconds", 300.0
                ),
                "lease_heartbeat": "enabled",
                "cancellation": "cooperative",
                "dead_letter_store": "sqlite",
            },
            "providers": list(providers),
            "workers": workers,
            "orchestration": orchestration,
            "central_authority": self.module_inventory(),
            "agents": self.agent_inventory()["state_counts"],
            "coordination": self.operational_monitor(),
        }
