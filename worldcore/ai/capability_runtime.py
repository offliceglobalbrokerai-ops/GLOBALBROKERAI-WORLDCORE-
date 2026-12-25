"""Executable contracts for every registered AI Orchestrator capability.

Each catalog entry receives its own bound handler and persistent tenant-scoped state.
The handlers share safe storage and service primitives; they do not pretend to be
500 separate AI models or 500 unrelated algorithms.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Callable

from worldcore.ai.central_coordination_catalog import CATALOG, CatalogDefinition
from worldcore.agents import list_agents


class CapabilityStateStore:
    """Tenant-scoped revisioned state for the 500 capability contracts."""

    def __init__(self, database_path: str) -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        with self._lock, self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_orchestrator_capability_state (
                    tenant_id TEXT NOT NULL,
                    capability_key TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, capability_key)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ai_orchestrator_capability_changes (
                    change_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    capability_key TEXT NOT NULL,
                    change_type TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    change_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_ai_orchestrator_capability_changes_tenant
                ON ai_orchestrator_capability_changes(tenant_id, change_id DESC)
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _json(value: Any) -> str:
        try:
            return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError("capability state must be JSON serializable") from exc

    def get(self, tenant_id: str, capability_key: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                """SELECT state_json, revision, updated_at
                   FROM ai_orchestrator_capability_state
                   WHERE tenant_id=? AND capability_key=?""",
                (tenant_id, capability_key),
            ).fetchone()
        if row is None:
            return None
        return {
            "state": json.loads(row["state_json"]),
            "revision": int(row["revision"]),
            "updated_at": row["updated_at"],
        }

    def initialize(self, tenant_id: str, capability_key: str, initial_state: dict[str, Any]) -> dict[str, Any]:
        state_json = self._json(initial_state)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """INSERT OR IGNORE INTO ai_orchestrator_capability_state
                   (tenant_id, capability_key, state_json, revision, updated_at)
                   VALUES (?, ?, ?, 1, ?)""",
                (tenant_id, capability_key, state_json, now),
            )
            row = connection.execute(
                """SELECT state_json, revision, updated_at
                   FROM ai_orchestrator_capability_state
                   WHERE tenant_id=? AND capability_key=?""",
                (tenant_id, capability_key),
            ).fetchone()
        return {
            "state": json.loads(row["state_json"]),
            "revision": int(row["revision"]),
            "updated_at": row["updated_at"],
            "created": int(row["revision"]) == 1,
        }

    def reconcile(
        self,
        tenant_id: str,
        capability_key: str,
        desired_state: dict[str, Any],
        expected_revision: int | None,
    ) -> dict[str, Any]:
        state_json = self._json(desired_state)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """SELECT revision FROM ai_orchestrator_capability_state
                   WHERE tenant_id=? AND capability_key=?""",
                (tenant_id, capability_key),
            ).fetchone()
            current_revision = int(row["revision"]) if row else 0
            if expected_revision is not None and expected_revision != current_revision:
                raise ValueError(
                    f"revision conflict: expected {expected_revision}, current {current_revision}"
                )
            next_revision = current_revision + 1
            if row is None:
                connection.execute(
                    """INSERT INTO ai_orchestrator_capability_state
                       (tenant_id, capability_key, state_json, revision, updated_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (tenant_id, capability_key, state_json, next_revision, now),
                )
            else:
                connection.execute(
                    """UPDATE ai_orchestrator_capability_state
                       SET state_json=?, revision=?, updated_at=?
                       WHERE tenant_id=? AND capability_key=? AND revision=?""",
                    (state_json, next_revision, now, tenant_id, capability_key, current_revision),
                )
            connection.execute(
                """INSERT INTO ai_orchestrator_capability_changes
                   (tenant_id, capability_key, change_type, revision, change_json, created_at)
                   VALUES (?, ?, 'state_reconciled', ?, ?, ?)""",
                (tenant_id, capability_key, next_revision, state_json, now),
            )
        return {
            "state": desired_state,
            "revision": next_revision,
            "updated_at": now,
            "previous_revision": current_revision,
        }

    def list_changes(self, tenant_id: str, capability_key: str, limit: int = 50) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                """SELECT change_id, change_type, revision, change_json, created_at
                   FROM ai_orchestrator_capability_changes
                   WHERE tenant_id=? AND capability_key=?
                   ORDER BY change_id DESC LIMIT ?""",
                (tenant_id, capability_key, limit),
            ).fetchall()
        return [{
            "change_id": row["change_id"],
            "change_type": row["change_type"],
            "revision": row["revision"],
            "change": json.loads(row["change_json"]),
            "created_at": row["created_at"],
        } for row in rows]


class CapabilityExecutionRuntime:
    """Binds 500 unique catalog entries to tenant-safe executable handlers."""

    def __init__(
        self,
        *,
        database_path: str,
        orchestrator: Any,
        task_store: Any,
        evidence_store: Any,
        agent_fleet: Any = None,
        omega_control_plane: Any = None,
        task_worker: Any = None,
    ) -> None:
        self.store = CapabilityStateStore(database_path)
        self.orchestrator = orchestrator
        self.task_store = task_store
        self.evidence_store = evidence_store
        self.agent_fleet = agent_fleet
        self.omega_control_plane = omega_control_plane
        self.task_worker = task_worker
        self.handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        for definition in CATALOG:
            self.handlers[definition.capability_key] = self._bind(definition)

    def _bind(self, definition: CatalogDefinition) -> Callable[[dict[str, Any]], dict[str, Any]]:
        def handler(payload: dict[str, Any]) -> dict[str, Any]:
            return self._execute_definition(definition, payload)
        handler.__name__ = "execute_" + definition.capability_key.replace(".", "_")
        handler.__doc__ = definition.description
        return handler

    def execute(
        self, subfunction_id: str, *, tenant_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        try:
            sequence = int(subfunction_id.rsplit(".", 1)[1])
        except (AttributeError, IndexError, ValueError) as exc:
            raise KeyError("Unknown subfunction") from exc
        definition = next((item for item in CATALOG if item.sequence == sequence), None)
        if definition is None:
            raise KeyError("Unknown subfunction")
        handler = self.handlers.get(definition.capability_key)
        if handler is None:
            raise RuntimeError("Capability handler is not registered")
        return handler(dict(payload or {}))

    def _snapshot(self, definition: CatalogDefinition, tenant_id: str) -> dict[str, Any]:
        providers = list(self.orchestrator.available_providers())
        result: dict[str, Any] = {
            "domain": definition.domain,
            "handler_domain": definition.handler_domain,
            "provider_count": len(providers),
            "providers": providers,
        }
        if definition.handler_domain in {"tasks", "priority", "processes"}:
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            counts: dict[str, int] = {}
            for task in tasks:
                counts[task["status"]] = counts.get(task["status"], 0) + 1
            result["task_count"] = len(tasks)
            result["task_status_counts"] = counts
        if definition.handler_domain == "agents":
            definitions = list_agents()
            result["agent_count"] = len(definitions)
            if self.agent_fleet is not None:
                result["agent_fleet"] = self.agent_fleet.status()
            else:
                result["agent_fleet"] = {"available": False}
        if definition.handler_domain == "workflows":
            if self.omega_control_plane is None:
                result["workflow_runtime"] = {"available": False}
            else:
                result["workflow_runtime"] = self.omega_control_plane.status().get(
                    "agent_coordination", {}
                )
        if definition.handler_domain == "monitoring":
            result["evidence_integrity"] = self.evidence_store.verify()
            result["tenant_evidence_count"] = len(
                self.evidence_store.list(tenant_id=tenant_id, limit=500)
            )
        if definition.handler_domain == "processes":
            result["worker_available"] = self.task_worker is not None
        return result

    def _execute_definition(
        self, definition: CatalogDefinition, payload: dict[str, Any]
    ) -> dict[str, Any]:
        tenant_id = payload.get("tenant_id")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required")
        verb = definition.capability_action
        normalized = verb.lower()
        current = self.store.get(tenant_id, definition.capability_key)

        if verb in {
            "Initialization", "Registration", "Creation", "Plan Creation",
            "Assignment Planning",
        }:
            initial = payload.get("initial_state", {"status": "initialized"})
            if not isinstance(initial, dict):
                raise ValueError("initial_state must be an object")
            state = self.store.initialize(tenant_id, definition.capability_key, initial)
            return self._result(definition, tenant_id, "initialized", state=state)

        if verb in {
            "Status Inspection", "Inventory", "Availability Assessment",
            "Readiness Check", "Performance Snapshot", "Workload Snapshot",
            "Queue Inspection", "Workload Summary", "Result Collection",
            "Completion Review", "Retention Inspection", "Inspection",
            "Status Reporting", "Collection", "Aggregation", "Failure Analysis",
            "Oversight Reporting", "Lifecycle Review",
        }:
            return self._result(
                definition, tenant_id, "inspected",
                state=current, service_snapshot=self._snapshot(definition, tenant_id),
            )

        if verb in {
            "Configuration Validation", "Validation", "Compatibility Check",
            "Route Validation", "Handoff Validation",
        }:
            configuration = payload.get("configuration", {})
            if not isinstance(configuration, dict):
                raise ValueError("configuration must be an object")
            encoded = CapabilityStateStore._json(configuration)
            if len(encoded.encode("utf-8")) > 65536:
                raise ValueError("configuration exceeds 64 KiB")
            provider = configuration.get("provider")
            if provider is not None and provider not in self.orchestrator.available_providers():
                raise ValueError("configuration references an unavailable provider")
            return self._result(
                definition, tenant_id, "valid",
                configuration_keys=sorted(configuration.keys()),
                configuration_digest=__import__("hashlib").sha256(encoded.encode("utf-8")).hexdigest(),
            )

        if verb in {
            "Dependency Resolution", "Dependency Planning", "Cycle Prevention",
            "Conflict Detection", "Disagreement Detection", "Evidence Alignment",
        }:
            dependencies = payload.get("dependencies", [])
            if not isinstance(dependencies, list) or len(dependencies) > 100:
                raise ValueError("dependencies must be a list of at most 100 capability keys")
            if any(not isinstance(item, str) or item not in {entry.capability_key for entry in CATALOG} for item in dependencies):
                raise ValueError("dependencies must contain known capability keys")
            if len(dependencies) != len(set(dependencies)):
                raise ValueError("dependencies must be unique")
            if definition.capability_key in dependencies:
                raise ValueError("a capability cannot depend on itself")
            states = {key: self.store.get(tenant_id, key) for key in dependencies}
            unresolved = [key for key, state in states.items() if state is None]
            return self._result(
                definition, tenant_id, "dependencies_resolved" if not unresolved else "dependencies_pending",
                dependencies=dependencies, unresolved=unresolved,
                ready=not unresolved,
            )

        if verb in {
            "Capability Mapping", "Routing Preparation", "Dispatch Preparation",
            "Selection", "Eligibility Evaluation",
        }:
            return self._result(
                definition, tenant_id, "mapped",
                mapping={
                    "main_function": "001. AI Orchestrator – Central AI Coordination",
                    "subfunction_id": f"001.{definition.sequence:03d}",
                    "capability_key": definition.capability_key,
                    "group": definition.group,
                    "domain": definition.domain,
                    "handler_domain": definition.handler_domain,
                    "bound_handler": True,
                },
                available_providers=list(self.orchestrator.available_providers()),
            )

        if verb in {
            "Access Evaluation", "Authorization", "Permission Review",
            "Approval Gate", "Tenant Ownership Check", "Tenant Isolation",
        }:
            resource_type = payload.get("resource_type")
            resource_id = payload.get("resource_id")
            owned = True
            if resource_type == "task" and resource_id:
                owned = self.task_store.get_task(str(resource_id), tenant_id=tenant_id) is not None
            elif resource_type == "workflow" and resource_id:
                if self.omega_control_plane is None:
                    owned = False
                else:
                    try:
                        self.omega_control_plane.get_agent_workflow(str(resource_id), tenant_id=tenant_id)
                    except KeyError:
                        owned = False
            if not owned:
                raise PermissionError("Resource is not accessible in this tenant")
            return self._result(
                definition, tenant_id, "authorized",
                tenant_scope_verified=True, resource_type=resource_type,
                resource_id=resource_id,
            )

        if verb in {
            "Health Assessment", "Availability Check", "Readiness Assessment",
            "Service Health", "Anomaly Inspection", "Failure Isolation",
            "Failure Capture", "Timeout Detection",
        }:
            snapshot = self._snapshot(definition, tenant_id)
            healthy = bool(snapshot.get("provider_count", 0))
            if definition.handler_domain == "processes":
                healthy = healthy and bool(snapshot.get("worker_available"))
            if definition.handler_domain == "agents":
                healthy = healthy and bool(snapshot.get("agent_fleet", {}).get("available", False))
            if definition.handler_domain == "workflows":
                healthy = healthy and bool(snapshot.get("workflow_runtime", {}).get("workflow_count", 0) >= 0)
            return self._result(
                definition, tenant_id, "healthy" if healthy else "degraded",
                healthy=healthy, service_snapshot=snapshot,
            )

        if verb in {
            "State Reconciliation", "Reconciliation", "Completion Reconciliation",
            "Step Reconciliation", "Fleet Reconciliation", "Policy Reconciliation",
        }:
            desired = payload.get("desired_state")
            if not isinstance(desired, dict):
                raise ValueError("desired_state must be an object")
            expected = payload.get("expected_revision")
            if expected is not None and (
                isinstance(expected, bool) or not isinstance(expected, int) or expected < 0
            ):
                raise ValueError("expected_revision must be a non-negative integer")
            state = self.store.reconcile(
                tenant_id, definition.capability_key, desired, expected
            )
            return self._result(definition, tenant_id, "reconciled", state=state)

        if verb in {
            "Change Recording", "Decision Recording", "Outcome Recording",
            "Decision Recording", "Result Intake",
        }:
            change = payload.get("change", payload.get("result", {}))
            if not isinstance(change, dict):
                raise ValueError("change/result must be an object")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "recorded", "last_change": change},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "recorded", state=state)

        if verb in {
            "Recovery Planning", "Retry Preparation", "Stale Recovery",
        }:
            if definition.handler_domain == "workflows" and payload.get("workflow_id"):
                if self.omega_control_plane is None:
                    raise RuntimeError("OMEGA workflow runtime is not attached")
                workflow = self.omega_control_plane.get_agent_workflow(
                    str(payload["workflow_id"]), tenant_id=tenant_id
                )
                return self._result(
                    definition, tenant_id, "recovery_plan_created",
                    resource_status=workflow.get("status"),
                    steps=["verify ownership", "inspect failed steps", "review retry eligibility", "require explicit dispatch"],
                )
            if definition.handler_domain in {"tasks", "priority", "processes"} and payload.get("task_id"):
                task = self.task_store.get_task(str(payload["task_id"]), tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                return self._result(
                    definition, tenant_id, "recovery_plan_created",
                    resource_status=task["status"],
                    steps=["inspect claim lease", "verify dependencies", "requeue only after stale-lease validation", "record completion evidence"],
                )
            return self._result(
                definition, tenant_id, "recovery_plan_created",
                steps=["inspect current state", "validate tenant ownership", "check dependencies", "require explicit approval before state-changing recovery"],
            )

        if verb in {
            "Prioritization", "Evaluation", "Assignment", "Update",
            "Queue Ordering", "Scheduling Fairness", "Deadline Assessment",
        }:
            if definition.handler_domain in {"tasks", "priority"} and payload.get("task_id"):
                task_id = str(payload["task_id"])
                if verb in {"Assignment", "Update", "Prioritization"} and "priority" in payload:
                    task = self.task_store.set_task_priority(
                        task_id, payload["priority"], tenant_id=tenant_id
                    )
                    if task is None:
                        raise KeyError("Queued task not found in tenant")
                    return self._result(definition, tenant_id, "updated", task=task)
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                return self._result(definition, tenant_id, "evaluated", task=task)
            return self._result(
                definition, tenant_id, "evaluated",
                policy=payload.get("policy", {}),
                service_snapshot=self._snapshot(definition, tenant_id),
            )

        if verb in {"Dispatch", "Parallel Evaluation"}:
            if definition.handler_domain == "processes":
                if self.task_worker is None:
                    raise RuntimeError("Task worker is not attached")
                task_id = payload.get("task_id")
                if not isinstance(task_id, str) or not task_id.strip():
                    raise ValueError("task_id is required")
                result = self.task_worker.run_task(task_id, tenant_id=tenant_id)
                return self._result(definition, tenant_id, "dispatched", task=result)
            if definition.handler_domain == "collaboration":
                routes = payload.get("routes")
                prompt = payload.get("prompt")
                if not isinstance(prompt, str) or not prompt.strip() or not isinstance(routes, list) or not 2 <= len(routes) <= 8:
                    raise ValueError("prompt and 2 to 8 explicit routes are required")
                results = []
                for route in routes:
                    if not isinstance(route, dict) or not route.get("provider") or not route.get("model"):
                        raise ValueError("each route requires provider and model")
                    try:
                        generated = self.orchestrator.generate(
                            __import__("worldcore.ai.orchestrator", fromlist=["GenerationRequest"]).GenerationRequest(
                                prompt=prompt, provider=route["provider"], model=route["model"]
                            )
                        )
                        results.append({"provider": generated.provider, "model": generated.model, "status": "succeeded", "text": generated.text})
                    except Exception as exc:
                        results.append({"provider": route["provider"], "model": route["model"], "status": "failed", "error": type(exc).__name__})
                return self._result(definition, tenant_id, "evaluated", results=results, fallback_used=False)
            raise ValueError("Dispatch is only available to process capabilities; collaboration uses explicit routes")

        return self._result(
            definition, tenant_id, "executed",
            service_snapshot=self._snapshot(definition, tenant_id),
            previous_state=current,
            contract_action=normalized,
        )

    @staticmethod
    def _result(
        definition: CatalogDefinition, tenant_id: str, status: str, **details: Any
    ) -> dict[str, Any]:
        return {
            "subfunction_id": f"001.{definition.sequence:03d}",
            "capability_key": definition.capability_key,
            "name": definition.name,
            "group": definition.group,
            "domain": definition.domain,
            "capability_action": definition.capability_action,
            "tenant_id": tenant_id,
            "status": status,
            **details,
        }
