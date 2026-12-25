"""Executable contracts for every registered AI Orchestrator capability.

Each catalog entry receives its own bound handler and persistent tenant-scoped state.
The handlers share safe storage and service primitives; they do not pretend to be
500 separate AI models or 500 unrelated algorithms.
"""
from __future__ import annotations

import json
import sqlite3
import hashlib
from datetime import datetime, timezone
from uuid import uuid4
from threading import RLock
from typing import Any, Callable

from worldcore.ai.central_coordination_catalog import CATALOG, CatalogDefinition
from worldcore.agents import list_agents
from worldcore.ai.orchestrator import GenerationRequest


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
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS ai_orchestrator_capability_changes_no_update
                BEFORE UPDATE ON ai_orchestrator_capability_changes
                BEGIN SELECT RAISE(ABORT, 'capability change history is append-only'); END
            """)
            connection.execute("""
                CREATE TRIGGER IF NOT EXISTS ai_orchestrator_capability_changes_no_delete
                BEFORE DELETE ON ai_orchestrator_capability_changes
                BEGIN SELECT RAISE(ABORT, 'capability change history is append-only'); END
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

    def initialize(
        self, tenant_id: str, capability_key: str, initial_state: dict[str, Any]
    ) -> dict[str, Any]:
        state_json = self._json(initial_state)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            inserted = connection.execute(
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
            "created": inserted.rowcount == 1,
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

    def list_changes(
        self, tenant_id: str, capability_key: str, limit: int = 50
    ) -> list[dict[str, Any]]:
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
        if subfunction_id != f"001.{sequence:03d}":
            raise KeyError("Unknown subfunction")
        definition = next((item for item in CATALOG if item.sequence == sequence), None)
        if definition is None:
            raise KeyError("Unknown subfunction")
        handler = self.handlers.get(definition.capability_key)
        if handler is None:
            raise RuntimeError("Capability handler is not registered")
        return handler(dict(payload or {}))

    def list_decision_center_capabilities(self, group_number: int | None = None):
        """Expose the separate 002 Decision Center catalog through AI Orchestrator."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not bound to AI Orchestrator")
        return self.omega_control_plane.list_orchestrator_decision_capabilities(group_number)

    def execute_decision_center_capability(
        self, subfunction_id: str, *, tenant_id: str, case_id: str,
        payload: dict[str, Any] | None = None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Route one 002 capability through the bound OMEGA control plane."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not bound to AI Orchestrator")
        return self.omega_control_plane.execute_orchestrator_decision_capability(
            subfunction_id, payload if payload is not None else {}, tenant_id, case_id,
            expected_revision=expected_revision,
        )

    def execute_decision_center_chain(
        self, subfunction_ids: list[str], *, tenant_id: str, case_id: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a connected 002 capability chain through OMEGA."""
        if self.omega_control_plane is None:
            raise RuntimeError("OMEGA Decision Center is not bound to AI Orchestrator")
        return self.omega_control_plane.execute_orchestrator_decision_chain(
            subfunction_ids, payload if payload is not None else {}, tenant_id, case_id
        )

    def is_provider_isolated(self, tenant_id: str, provider: str) -> bool:
        isolation_key = CATALOG[58].capability_key
        state = self.store.get(tenant_id, isolation_key)
        if state is None:
            return False
        return (
            state["state"].get("provider") == provider
            and state["state"].get("isolated") is True
        )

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
                fleet = self.agent_fleet.status(tenant_id=tenant_id)
                result["agent_fleet"] = {
                    "available": True,
                    "agent_count": fleet.get("agent_count", 0),
                    "configured_handler_count": fleet.get("configured_handler_count", 0),
                    "max_concurrency": fleet.get("max_concurrency", 0),
                    "execution_mode": fleet.get("execution_mode"),
                    "durable_storage": fleet.get("durable_storage", False),
                }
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
        current = self.store.get(tenant_id, definition.capability_key)

        if verb == "Creation" and definition.handler_domain == "requests":
            prompt = payload.get("prompt")
            provider = payload.get("provider")
            model = payload.get("model")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("an available provider must be explicitly selected")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            request_state = {
                "status": "accepted",
                "prompt_digest": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "provider": provider,
                "model": model,
            }
            state = self.store.reconcile(
                tenant_id, definition.capability_key, request_state,
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "request_created", state=state)

        if verb == "Creation" and definition.handler_domain == "tasks":
            prompt = payload.get("prompt")
            provider = payload.get("provider")
            model = payload.get("model")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("an available provider must be explicitly selected")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            dependencies = payload.get("depends_on", [])
            if not isinstance(dependencies, list):
                raise ValueError("depends_on must be a list of task IDs")
            task = self.task_store.create_task(
                prompt=prompt, provider=provider, model=model, tenant_id=tenant_id,
                priority=payload.get("priority", 0), depends_on=dependencies,
            )
            return self._result(definition, tenant_id, "task_created", task=task)

        if verb == "Creation" and definition.handler_domain == "workflows":
            if self.omega_control_plane is None:
                raise RuntimeError("OMEGA workflow runtime is not attached")
            objective = payload.get("objective")
            if not isinstance(objective, str) or not objective.strip():
                raise ValueError("objective must be a non-empty string")
            attempts = payload.get("max_attempts", 3)
            if (
                isinstance(attempts, bool)
                or not isinstance(attempts, int)
                or not 1 <= attempts <= 5
            ):
                raise ValueError("max_attempts must be between 1 and 5")
            workflow = self.omega_control_plane.create_agent_workflow(
                objective, attempts, tenant_id=tenant_id
            )
            return self._result(definition, tenant_id, "workflow_created", workflow=workflow)

        if verb == "Registration" and definition.handler_domain == "models":
            provider = payload.get("provider")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("provider must reference an explicitly registered provider")
            model = payload.get("model")
            if model is not None and (not isinstance(model, str) or not model.strip()):
                raise ValueError("model must be a non-empty string when supplied")
            if self.is_provider_isolated(tenant_id, provider):
                raise ValueError("provider is isolated for this tenant")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "registered_route", "provider": provider, "model": model},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "route_registered", state=state)

        if verb == "Plan Creation" and definition.handler_domain == "collaboration":
            prompt = payload.get("prompt")
            routes = payload.get("routes")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt is required")
            if not isinstance(routes, list) or not 2 <= len(routes) <= 8:
                raise ValueError("two to eight explicit routes are required")
            for route in routes:
                if (
                    not isinstance(route, dict)
                    or not route.get("provider")
                    or not route.get("model")
                ):
                    raise ValueError("each route requires provider and model")
                if route["provider"] not in self.orchestrator.available_providers():
                    raise ValueError("every route must use an available provider")
                if self.is_provider_isolated(tenant_id, route["provider"]):
                    raise ValueError("plan contains a provider isolated for this tenant")
            plan = {
                "prompt_digest": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "routes": routes,
            }
            state = self.store.reconcile(
                tenant_id, definition.capability_key, {"status": "planned", **plan},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "plan_created", state=state)

        if verb == "Assignment Planning" and definition.handler_domain == "agents":
            agent_id = payload.get("agent_id")
            if not isinstance(agent_id, str) or not any(
                item["agent_id"] == agent_id for item in list_agents()
            ):
                raise ValueError("agent_id must identify a registered agent")
            if self.agent_fleet is None:
                return self._result(
                    definition, tenant_id, "unavailable",
                    reason="agent_fleet_not_attached",
                )
            if not self.agent_fleet.has_handler(agent_id):
                return self._result(
                    definition, tenant_id, "blocked",
                    reason="agent_handler_not_configured",
                )
            objective = payload.get("objective")
            if not isinstance(objective, str) or not objective.strip():
                raise ValueError("objective must be a non-empty string")
            # IDs are generated centrally so tenants cannot collide on caller-chosen IDs.
            task_id = str(uuid4())
            task = self.agent_fleet.submit_task(
                task_id, agent_id, objective, tenant_id=tenant_id
            )
            assignment = {
                "agent_id": agent_id,
                "task_id": task.task_id,
                "status": "queued",
            }
            state = self.store.reconcile(
                tenant_id, definition.capability_key, assignment,
                current["revision"] if current else 0,
            )
            return self._result(
                definition, tenant_id, "assignment_queued",
                task=task.__dict__, state=state,
            )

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
            "Queue Inspection", "Workload Summary", "Inspection",
            "Status Reporting", "Oversight Reporting", "Lifecycle Review",
        } and not (verb == "Readiness Check" and definition.handler_domain == "processes"):
            return self._result(
                definition, tenant_id, "inspected",
                state=current, service_snapshot=self._snapshot(definition, tenant_id),
            )

        if verb == "Route Validation":
            routes = payload.get("routes", [])
            if not isinstance(routes, list) or not routes:
                raise ValueError("routes must be a non-empty list")
            seen = set()
            for route in routes:
                if not isinstance(route, dict):
                    raise ValueError("each route must be an object")
                provider = route.get("provider")
                model = route.get("model")
                if (
                    not isinstance(provider, str)
                    or provider not in self.orchestrator.available_providers()
                ):
                    raise ValueError("each route requires an available explicit provider")
                if not isinstance(model, str) or not model.strip():
                    raise ValueError("each route requires an explicit model")
                if self.is_provider_isolated(tenant_id, provider):
                    raise ValueError("route references a provider isolated for this tenant")
                key = (provider, model)
                if key in seen:
                    raise ValueError("provider/model routes must be unique")
                seen.add(key)
            return self._result(definition, tenant_id, "routes_validated", route_count=len(routes))

        if verb == "Validation" and definition.handler_domain == "requests":
            prompt = payload.get("prompt")
            provider = payload.get("provider")
            model = payload.get("model")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt must be a non-empty string")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("provider must be explicitly selected from available providers")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            return self._result(
                definition, tenant_id, "valid",
                provider=provider, model=model, prompt_length=len(prompt),
            )

        if verb == "Validation" and definition.handler_domain == "workflows":
            objective = payload.get("objective")
            attempts = payload.get("max_attempts", 3)
            if not isinstance(objective, str) or not objective.strip():
                raise ValueError("objective must be a non-empty string")
            if (
                isinstance(attempts, bool)
                or not isinstance(attempts, int)
                or not 1 <= attempts <= 10
            ):
                raise ValueError("max_attempts must be between 1 and 10")
            return self._result(
                definition, tenant_id, "valid",
                objective_length=len(objective), max_attempts=attempts,
            )

        if verb == "Compatibility Check" and definition.handler_domain == "models":
            provider = payload.get("provider")
            model = payload.get("model")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("provider is unavailable")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            return self._result(
                definition, tenant_id, "compatible",
                provider=provider, model=model,
            )

        if verb in {
            "Configuration Validation", "Validation", "Compatibility Check",
            "Route Validation",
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
                configuration_digest=hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
            )

        if verb == "Dependency Planning" and definition.handler_domain == "workflows":
            edges = payload.get("step_dependencies", [])
            if not isinstance(edges, list) or len(edges) > 200:
                raise ValueError("step_dependencies must be a list of at most 200 edges")
            graph: dict[str, set[str]] = {}
            nodes: set[str] = set()
            for edge in edges:
                if not isinstance(edge, dict):
                    raise ValueError("each step dependency must be an object")
                source = edge.get("step_id")
                target = edge.get("depends_on")
                if (
                not isinstance(source, str) or not source.strip()
                or not isinstance(target, str) or not target.strip()
            ):
                    raise ValueError("each edge requires step_id and depends_on")
                if source == target:
                    raise ValueError("workflow step cannot depend on itself")
                graph.setdefault(source, set()).add(target)
                nodes.update((source, target))
            visiting: set[str] = set()
            visited: set[str] = set()
            execution_order: list[str] = []
            def visit(node: str) -> None:
                if node in visiting:
                    raise ValueError("workflow step dependency graph contains a cycle")
                if node in visited:
                    return
                visiting.add(node)
                for dependency in graph.get(node, set()):
                    visit(dependency)
                visiting.remove(node)
                visited.add(node)
                execution_order.append(node)
            for node in sorted(nodes):
                visit(node)
            return self._result(
                definition, tenant_id, "dependency_plan_validated",
                step_count=len(nodes), edge_count=len(edges),
                execution_order=execution_order,
            )

        if verb == "Disagreement Detection" and definition.handler_domain == "collaboration":
            results = payload.get("results")
            if not isinstance(results, list) or len(results) < 2:
                raise ValueError("at least two results are required")
            normalized_results = [
                CapabilityStateStore._json(item) for item in results
            ]
            distinct = sorted(set(normalized_results))
            return self._result(
                definition, tenant_id, "disagreement_detected",
                disagreement=len(distinct) > 1,
                distinct_result_count=len(distinct),
                result_count=len(results),
            )

        if verb == "Conflict Detection" and definition.handler_domain == "priority":
            task_ids = payload.get("task_ids", [])
            if not isinstance(task_ids, list) or len(task_ids) > 100:
                raise ValueError("task_ids must be a list of at most 100 IDs")
            if any(not isinstance(item, str) or not item.strip() for item in task_ids):
                raise ValueError("every task_id must be a non-empty string")
            if len(task_ids) != len(set(task_ids)):
                raise ValueError("task_ids must be unique")
            tasks = []
            conflicts = []
            for task_id in task_ids:
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("A task is not accessible in this tenant")
                dependencies = self.task_store.list_task_dependencies(
                    task_id, tenant_id=tenant_id
                ) or []
                if task["status"] == "running" and any(
                    item["status"] != "succeeded" for item in dependencies
                ):
                    conflicts.append({
                        "task_id": task_id,
                        "reason": "running_task_has_unmet_dependencies",
                    })
                tasks.append(task)
            return self._result(
                definition, tenant_id, "conflicts_checked",
                task_count=len(tasks), conflicts=conflicts,
                conflict_count=len(conflicts),
            )

        if verb == "Cycle Prevention" and definition.handler_domain == "priority":
            task_id = payload.get("task_id")
            dependency_id = payload.get("depends_on_task_id")
            if not isinstance(task_id, str) or not isinstance(dependency_id, str):
                raise ValueError("task_id and depends_on_task_id are required")
            self.task_store.add_task_dependency(
                task_id, dependency_id, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id, "dependency_added_without_cycle",
                task_id=task_id, depends_on_task_id=dependency_id,
            )

        if verb in {
            "Dependency Resolution", "Dependency Planning", "Cycle Prevention",
            "Conflict Detection", "Disagreement Detection", "Evidence Alignment",
        }:
            dependencies = payload.get("dependencies", [])
            if not isinstance(dependencies, list) or len(dependencies) > 100:
                raise ValueError("dependencies must be a list of at most 100 capability keys")
            known_keys = {entry.capability_key for entry in CATALOG}
            if any(
                not isinstance(item, str) or item not in known_keys
                for item in dependencies
            ):
                raise ValueError("dependencies must contain known capability keys")
            if len(dependencies) != len(set(dependencies)):
                raise ValueError("dependencies must be unique")
            if definition.capability_key in dependencies:
                raise ValueError("a capability cannot depend on itself")
            states = {key: self.store.get(tenant_id, key) for key in dependencies}
            unresolved = [key for key, state in states.items() if state is None]
            return self._result(
                definition, tenant_id,
                "dependencies_resolved" if not unresolved else "dependencies_pending",
                dependencies=dependencies, unresolved=unresolved,
                ready=not unresolved,
            )

        if verb == "Failure Isolation" and definition.handler_domain == "models":
            provider = payload.get("provider")
            mode = payload.get("mode")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("provider must reference an available provider")
            if mode not in {"isolate", "restore"}:
                raise ValueError("mode must be isolate or restore")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {
                    "provider": provider,
                    "isolated": mode == "isolate",
                    "status": "isolated" if mode == "isolate" else "available",
                },
                current["revision"] if current else 0,
            )
            return self._result(
                definition, tenant_id,
                "provider_isolated" if mode == "isolate" else "provider_restored",
                provider=provider, isolated=mode == "isolate", state=state,
            )

        if verb == "Selection" and definition.handler_domain == "models":
            provider = payload.get("provider")
            model = payload.get("model")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("provider must be explicitly selected from available providers")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("model must be explicitly selected")
            if self.is_provider_isolated(tenant_id, provider):
                raise ValueError("provider is isolated for this tenant")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "selected", "provider": provider, "model": model},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "route_selected", state=state)

        if verb == "Eligibility Evaluation" and definition.handler_domain == "agents":
            agent_id = payload.get("agent_id")
            if not isinstance(agent_id, str) or not agent_id.strip():
                raise ValueError("agent_id is required")
            known = any(item["agent_id"] == agent_id for item in list_agents())
            configured = bool(known and self.agent_fleet and self.agent_fleet.has_handler(agent_id))
            return self._result(
                definition, tenant_id, "eligible" if configured else "ineligible",
                registered=known, handler_configured=configured,
            )

        if verb == "Routing Preparation" and definition.handler_domain == "requests":
            provider = payload.get("provider")
            model = payload.get("model")
            if (
                not isinstance(provider, str)
                or provider not in self.orchestrator.available_providers()
            ):
                raise ValueError("routing preparation requires an available explicit provider")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("routing preparation requires an explicit model")
            if self.is_provider_isolated(tenant_id, provider):
                raise ValueError("provider is isolated for this tenant")
            return self._result(
                definition, tenant_id, "route_prepared",
                route={"provider": provider, "model": model},
                fallback_used=False,
            )

        if verb in {
            "Capability Mapping", "Routing Preparation",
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

        if verb == "Tenant Ownership Check" and definition.handler_domain == "workflows":
            workflow_id = payload.get("workflow_id")
            if not isinstance(workflow_id, str) or not workflow_id.strip():
                raise ValueError("workflow_id is required")
            if self.omega_control_plane is None:
                raise RuntimeError("OMEGA workflow runtime is not attached")
            workflow = self.omega_control_plane.get_agent_workflow(
                workflow_id, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id, "ownership_verified",
                workflow_id=workflow_id, owner_tenant_id=tenant_id,
                workflow_status=workflow.get("status"),
            )

        if verb == "Permission Review" and definition.handler_domain == "agents":
            agent_id = payload.get("agent_id")
            if not isinstance(agent_id, str) or not agent_id.strip():
                raise ValueError("agent_id is required")
            registered = any(item["agent_id"] == agent_id for item in list_agents())
            configured = bool(
                registered and self.agent_fleet
                and self.agent_fleet.has_handler(agent_id)
            )
            return self._result(
                definition, tenant_id, "permitted" if configured else "not_permitted",
                registered=registered, handler_configured=configured,
                permission_basis="registered_agent_with_configured_handler",
            )

        if verb in {
            "Access Evaluation", "Authorization", "Permission Review",
            "Tenant Ownership Check",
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
                        self.omega_control_plane.get_agent_workflow(
                            str(resource_id), tenant_id=tenant_id
                        )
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
            "Service Health", "Anomaly Inspection",
        }:
            snapshot = self._snapshot(definition, tenant_id)
            healthy = bool(snapshot.get("provider_count", 0))
            if definition.handler_domain == "processes":
                healthy = healthy and bool(snapshot.get("worker_available"))
            if definition.handler_domain == "agents":
                healthy = healthy and bool(snapshot.get("agent_fleet", {}).get("available", False))
            if definition.handler_domain == "workflows":
                healthy = healthy and bool(
                    snapshot.get("workflow_runtime", {}).get("workflow_count", 0) >= 0
                )
            return self._result(
                definition, tenant_id, "healthy" if healthy else "degraded",
                healthy=healthy, service_snapshot=snapshot,
            )

        if (
            verb in {"Step Reconciliation", "State Reconciliation"}
            and definition.handler_domain == "workflows"
        ):
            if self.omega_control_plane is None:
                raise RuntimeError("OMEGA workflow runtime is not attached")
            workflow_id = payload.get("workflow_id")
            if not isinstance(workflow_id, str) or not workflow_id.strip():
                raise ValueError("workflow_id is required")
            workflow = self.omega_control_plane.get_agent_workflow(
                workflow_id, tenant_id=tenant_id
            )
            reconciled = self.omega_control_plane.reconcile_agent_workflow(
                workflow_id, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id, "workflow_reconciled",
                previous_status=workflow.get("status"), workflow=reconciled,
            )

        if verb in {
            "State Reconciliation", "Reconciliation", "Policy Reconciliation",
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
            "Recovery Planning",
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
                    steps=[
                        "verify ownership", "inspect failed steps",
                        "review retry eligibility", "require explicit dispatch",
                    ],
                )
            if (
                definition.handler_domain in {"tasks", "priority", "processes"}
                and payload.get("task_id")
            ):
                task = self.task_store.get_task(str(payload["task_id"]), tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                return self._result(
                    definition, tenant_id, "recovery_plan_created",
                    resource_status=task["status"],
                    steps=[
                        "inspect claim lease", "verify dependencies",
                        "requeue only after stale-lease validation",
                        "record completion evidence",
                    ],
                )
            return self._result(
                definition, tenant_id, "recovery_plan_created",
                steps=[
                    "inspect current state", "validate tenant ownership",
                    "check dependencies",
                    "require explicit approval before state-changing recovery",
                ],
            )

        if verb == "Prioritization" and definition.handler_domain == "requests":
            priority = payload.get("priority", 0)
            if (
                isinstance(priority, bool) or not isinstance(priority, int)
                or not -100 <= priority <= 100
            ):
                raise ValueError("priority must be an integer between -100 and 100")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "prioritized", "priority": priority},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "prioritized", state=state)

        if verb == "Queue Ordering" and definition.handler_domain == "priority":
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            ordered = sorted(
                tasks,
                key=lambda item: (
                    -int(item.get("priority", 0)),
                    item.get("created_at", ""), item["task_id"],
                ),
            )
            return self._result(
                definition, tenant_id, "queue_ordered",
                task_ids=[item["task_id"] for item in ordered],
                priorities=[item.get("priority", 0) for item in ordered],
            )

        if verb == "Scheduling Fairness" and definition.handler_domain == "priority":
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            queued = [item for item in tasks if item["status"] == "queued"]
            priority_counts: dict[str, int] = {}
            for item in queued:
                key = str(item.get("priority", 0))
                priority_counts[key] = priority_counts.get(key, 0) + 1
            return self._result(
                definition, tenant_id, "fairness_assessed",
                queued_count=len(queued), priority_distribution=priority_counts,
                fairness_policy="priority_desc_then_created_at_then_task_id",
            )

        if verb in {
            "Prioritization", "Evaluation", "Assignment", "Update",
            "Queue Ordering", "Scheduling Fairness",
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
                if (
                    not isinstance(prompt, str) or not prompt.strip()
                    or not isinstance(routes, list) or not 2 <= len(routes) <= 8
                ):
                    raise ValueError("prompt and 2 to 8 explicit routes are required")
                results = []
                for route in routes:
                    if (
                        not isinstance(route, dict)
                        or not route.get("provider")
                        or not route.get("model")
                    ):
                        raise ValueError("each route requires provider and model")
                    if self.is_provider_isolated(tenant_id, route["provider"]):
                        results.append({
                            "provider": route["provider"],
                            "model": route["model"],
                            "status": "failed",
                            "error": "provider_isolated",
                        })
                        continue
                    try:
                        generated = self.orchestrator.generate(
                            GenerationRequest(
                                prompt=prompt, provider=route["provider"], model=route["model"]
                            )
                        )
                        results.append({
                            "provider": generated.provider,
                            "model": generated.model,
                            "status": "succeeded",
                            "text": generated.text,
                        })
                    except Exception as exc:
                        results.append({
                            "provider": route["provider"],
                            "model": route["model"],
                            "status": "failed",
                            "error": type(exc).__name__,
                        })
                return self._result(
                    definition, tenant_id, "evaluated",
                    results=results, fallback_used=False,
                )
            raise ValueError(
                "Dispatch is only available to process capabilities; "
                "collaboration uses explicit routes"
            )

        # Request intake: deterministic normalization, classification and deduplication.
        if verb == "Normalization":
            text = payload.get("prompt", payload.get("text"))
            if not isinstance(text, str) or not text.strip():
                raise ValueError("prompt or text must be a non-empty string")
            normalized_text = " ".join(text.split())
            return self._result(
                definition, tenant_id, "normalized",
                text=normalized_text, original_length=len(text),
                normalized_length=len(normalized_text),
            )

        if verb == "Classification":
            request_type = payload.get("request_type")
            allowed = {"generation", "analysis", "planning", "coding", "retrieval", "other"}
            if request_type not in allowed:
                raise ValueError("request_type must be one of the documented request classes")
            return self._result(
                definition, tenant_id, "classified",
                request_type=request_type, classification_source="explicit_caller_label",
            )

        if verb == "Deduplication":
            request_data = payload.get("request")
            if not isinstance(request_data, dict):
                raise ValueError("request must be an object")
            digest = hashlib.sha256(
                CapabilityStateStore._json(request_data).encode("utf-8")
            ).hexdigest()
            duplicate = bool(current and current["state"].get("request_digest") == digest)
            if not duplicate:
                state = self.store.reconcile(
                    tenant_id, definition.capability_key,
                    {"request_digest": digest, "status": "seen"},
                    current["revision"] if current else 0,
                )
            else:
                state = current
            return self._result(
                definition, tenant_id, "duplicate" if duplicate else "unique",
                duplicate=duplicate, request_digest=digest, state=state,
            )

        if verb == "Retention Review":
            retention_days = payload.get("retention_days", 30)
            if (
                isinstance(retention_days, bool)
                or not isinstance(retention_days, int)
                or not 1 <= retention_days <= 3650
            ):
                raise ValueError("retention_days must be between 1 and 3650")
            return self._result(
                definition, tenant_id, "retention_reviewed",
                retention_days=retention_days,
                automatic_deletion=False,
                policy="retention is reviewed only; no data is deleted",
            )

        # Process execution and recovery always remain explicitly tenant-bound.
        if verb in {"Claim Coordination", "Dispatch"} and definition.handler_domain == "processes":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            if self.task_worker is None:
                return self._result(
                    definition, tenant_id, "unavailable",
                    reason="task_worker_not_attached",
                )
            task = self.task_worker.run_task(task_id, tenant_id=tenant_id)
            return self._result(
                definition, tenant_id,
                "completed" if task else "not_claimed", task=task,
            )

        if verb == "Heartbeat Renewal":
            task_id = payload.get("task_id")
            claim_token = payload.get("claim_token")
            if not isinstance(task_id, str) or not isinstance(claim_token, str):
                raise ValueError("task_id and claim_token are required")
            if self.task_store.get_task(task_id, tenant_id=tenant_id) is None:
                raise KeyError("Task not found in tenant")
            renewed = self.task_store.renew_task_lease(
                task_id, claim_token, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id,
                "renewed" if renewed else "lease_not_owned", renewed=renewed,
            )

        if verb == "Timeout Detection":
            task_id = payload.get("task_id")
            threshold = payload.get("stale_after_seconds", 900)
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            if (
                isinstance(threshold, bool) or not isinstance(threshold, int)
                or not 1 <= threshold <= 604800
            ):
                raise ValueError("stale_after_seconds must be between 1 and 604800")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            claimed_at = task.get("claimed_at")
            age_seconds = None
            if claimed_at:
                try:
                    started = datetime.fromisoformat(str(claimed_at).replace("Z", "+00:00"))
                    age_seconds = max(
                        0,
                        int((datetime.now(timezone.utc) - started).total_seconds()),
                    )
                except ValueError:
                    raise ValueError("stored claimed_at timestamp is invalid")
            return self._result(
                definition, tenant_id, "timeout_assessed",
                task_id=task_id, age_seconds=age_seconds,
                stale=bool(age_seconds is not None and age_seconds >= threshold),
            )

        if verb == "Failure Capture":
            task_id = payload.get("task_id")
            claim_token = payload.get("claim_token")
            error = payload.get("error")
            if not all(
                isinstance(value, str) and value.strip()
                for value in (task_id, claim_token, error)
            ):
                raise ValueError("task_id, claim_token and error are required")
            if self.task_store.get_task(task_id, tenant_id=tenant_id) is None:
                raise KeyError("Task not found in tenant")
            failed = self.task_store.set_task_state(
                task_id, "failed", error=error[:2000], claim_token=claim_token
            )
            if failed is None:
                raise ValueError("task failure could not be recorded with this claim token")
            failed.pop("claim_token", None)
            return self._result(definition, tenant_id, "failure_recorded", task=failed)

        if verb == "Retry Preparation":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.retry_failed_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            return self._result(definition, tenant_id, "retry_queued", task=task)

        if verb == "Stale Recovery":
            threshold = payload.get("stale_after_seconds", 900)
            if (
                isinstance(threshold, bool) or not isinstance(threshold, int)
                or not 1 <= threshold <= 604800
            ):
                raise ValueError("stale_after_seconds must be between 1 and 604800")
            recovered = self.task_store.recover_stale_tasks(
                threshold, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id, "stale_tasks_recovered",
                recovered_count=recovered,
            )

        if verb == "Completion Reconciliation":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            dependencies = self.task_store.list_task_dependencies(
                task_id, tenant_id=tenant_id
            ) or []
            return self._result(
                definition, tenant_id, "completion_reconciled",
                task_status=task["status"],
                dependencies_succeeded=all(item["status"] == "succeeded" for item in dependencies),
                terminal=task["status"] in {"succeeded", "failed"},
            )

        # Model collaboration: scores and quality checks are deterministic and auditable.
        if verb == "Consensus Scoring":
            results = payload.get("results")
            if not isinstance(results, list) or not results:
                raise ValueError("results must be a non-empty list")
            succeeded = sum(
                isinstance(item, dict) and item.get("status") == "succeeded"
                for item in results
            )
            score = round(succeeded / len(results), 4)
            return self._result(
                definition, tenant_id, "scored",
                consensus_score=score, successful_results=succeeded,
                total_results=len(results), automatic_decision=False,
            )

        if verb == "Conflict Resolution":
            candidates = payload.get("candidates")
            selected_id = payload.get("selected_id")
            if not isinstance(candidates, list) or not candidates:
                raise ValueError("candidates must be a non-empty list")
            if not isinstance(selected_id, str) or not selected_id:
                raise ValueError("selected_id must identify an explicitly selected candidate")
            selected = next(
                (
                    item for item in candidates
                    if isinstance(item, dict) and item.get("id") == selected_id
                ),
                None,
            )
            if selected is None:
                raise ValueError("selected_id does not match a candidate")
            return self._result(
                definition, tenant_id, "resolved_by_explicit_selection",
                selected=selected, decision_source="explicit_user_selection",
            )

        if verb == "Quality Assessment":
            output = payload.get("output")
            if not isinstance(output, str):
                raise ValueError("output must be a string")
            checks = {
                "non_empty": bool(output.strip()),
                "within_size_limit": len(output) <= 200000,
                "no_nul_bytes": "\x00" not in output,
            }
            return self._result(
                definition, tenant_id, "assessed",
                checks=checks, passed=all(checks.values()),
                character_count=len(output),
            )

        # Agent capability and handoff controls use the real registered fleet.
        if verb == "Capability Inspection":
            agent_id = payload.get("agent_id")
            if not isinstance(agent_id, str) or not agent_id.strip():
                raise ValueError("agent_id is required")
            agent = next((item for item in list_agents() if item["agent_id"] == agent_id), None)
            if agent is None:
                raise KeyError("Agent is not registered")
            configured = bool(self.agent_fleet and self.agent_fleet.has_handler(agent_id))
            return self._result(
                definition, tenant_id, "inspected",
                agent=agent, handler_configured=configured,
            )

        if verb == "Handoff Validation" and definition.handler_domain == "agents":
            source_id = payload.get("source_agent_id")
            target_id = payload.get("target_agent_id")
            known = {item["agent_id"] for item in list_agents()}
            if source_id not in known or target_id not in known or source_id == target_id:
                raise ValueError("handoff requires two distinct registered agents")
            configured = bool(self.agent_fleet and self.agent_fleet.has_handler(target_id))
            return self._result(
                definition, tenant_id, "valid" if configured else "target_handler_unavailable",
                source_agent_id=source_id, target_agent_id=target_id,
                target_handler_configured=configured,
            )

        if verb == "Result Intake":
            result_data = payload.get("result")
            if not isinstance(result_data, dict):
                raise ValueError("result must be an object")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "received", "result": result_data},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "received", state=state)

        if verb == "Fleet Reconciliation":
            registered = list_agents()
            configured = [
                item["agent_id"] for item in registered
                if self.agent_fleet is not None and self.agent_fleet.has_handler(item["agent_id"])
            ]
            return self._result(
                definition, tenant_id, "reconciled",
                registered_count=len(registered), configured_handler_count=len(configured),
                missing_handler_ids=[
                    item["agent_id"] for item in registered
                    if item["agent_id"] not in configured
                ],
            )

        # Task distribution and priority controls.
        if verb == "Readiness Check" and definition.handler_domain == "processes":
            task_id = payload.get("task_id")

            # A task-specific check validates tenant ownership and dependencies.
            if task_id is not None:
                if not isinstance(task_id, str) or not task_id.strip():
                    raise ValueError("task_id must be a non-empty string")
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                dependencies = self.task_store.list_task_dependencies(
                    task_id, tenant_id=tenant_id
                ) or []
                ready = task["status"] == "queued" and all(
                    item["status"] == "succeeded" for item in dependencies
                )
                return self._result(
                    definition, tenant_id, "ready" if ready else "blocked",
                    task_id=task_id, ready=ready, dependencies=dependencies,
                )

            # A process-level check must also be executable without a task_id.
            snapshot = self._snapshot(definition, tenant_id)
            worker_available = bool(snapshot.get("worker_available", False))
            task_counts = snapshot.get("task_status_counts", {})
            return self._result(
                definition, tenant_id, "ready" if worker_available else "blocked",
                ready=worker_available,
                worker_available=worker_available,
                task_count=snapshot.get("task_count", 0),
                queued_task_count=task_counts.get("queued", 0),
                task_status_counts=task_counts,
                service_snapshot=snapshot,
            )

        if verb == "Result Collection":
            if definition.handler_domain in {"tasks"}:
                task_id = payload.get("task_id")
                if not isinstance(task_id, str) or not task_id.strip():
                    raise ValueError("task_id is required")
                task = self.task_store.get_task(task_id, tenant_id=tenant_id)
                if task is None:
                    raise KeyError("Task not found in tenant")
                return self._result(
                    definition, tenant_id, "result_collected",
                    task_id=task_id, status=task["status"],
                    result=task.get("result"), error=task.get("error"),
                )
            results = payload.get("results")
            if not isinstance(results, list):
                raise ValueError("results must be a list")
            return self._result(
                definition, tenant_id, "results_collected",
                result_count=len(results), results=results,
            )

        if verb == "Completion Review":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            return self._result(
                definition, tenant_id, "reviewed",
                task_id=task_id, terminal=task["status"] in {"succeeded", "failed"},
                status=task["status"], has_result=bool(task.get("result")),
                has_error=bool(task.get("error")),
            )

        if verb == "Retention Inspection":
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            return self._result(
                definition, tenant_id, "retention_inspected",
                record_count=len(tasks), oldest_created_at=min(
                    (item["created_at"] for item in tasks if item.get("created_at")),
                    default=None,
                ),
                deletion_performed=False,
            )

        if verb == "Tenant Isolation":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            return self._result(
                definition, tenant_id, "isolated",
                task_id=task_id, owner_verified=True,
            )

        if verb == "Dispatch Preparation":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            dependencies = self.task_store.list_task_dependencies(
                task_id, tenant_id=tenant_id
            ) or []
            ready = task["status"] == "queued" and all(
                item["status"] == "succeeded" for item in dependencies
            )
            provider_available = task["provider"] in self.orchestrator.available_providers()
            return self._result(
                definition, tenant_id, "ready" if ready and provider_available else "blocked",
                task_id=task_id, dependencies_ready=ready, provider_available=provider_available,
            )

        if verb in {"Readiness Calculation", "Deadline Assessment"}:
            if verb == "Deadline Assessment":
                deadline = payload.get("deadline")
                if not isinstance(deadline, str):
                    raise ValueError("deadline must be an ISO-8601 timestamp")
                try:
                    parsed = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError("deadline must be a valid ISO-8601 timestamp") from exc
                if parsed.tzinfo is None:
                    raise ValueError("deadline must include a timezone")
                seconds = int((parsed - datetime.now(timezone.utc)).total_seconds())
                return self._result(
                    definition, tenant_id, "deadline_assessed",
                    overdue=seconds < 0, seconds_remaining=seconds,
                )
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            dependencies = self.task_store.list_task_dependencies(
                task_id, tenant_id=tenant_id
            ) or []
            ready = task["status"] == "queued" and all(
                item["status"] == "succeeded" for item in dependencies
            )
            return self._result(
                definition, tenant_id, "ready" if ready else "blocked",
                task_id=task_id, dependencies=dependencies, ready=ready,
            )

        if (
            verb in {"Collection", "Tenant Evidence Retrieval"}
            and definition.handler_domain == "monitoring"
        ):
            limit = payload.get("limit", 100)
            return self._result(
                definition, tenant_id,
                "retrieved" if verb == "Tenant Evidence Retrieval" else "collected",
                evidence=self.evidence_store.list(tenant_id=tenant_id, limit=limit),
            )

        if verb == "Aggregation" and definition.handler_domain == "monitoring":
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            counts: dict[str, int] = {}
            by_function: dict[str, int] = {}
            for entry in entries:
                counts[entry["outcome"]] = counts.get(entry["outcome"], 0) + 1
                key = entry["subfunction_id"]
                by_function[key] = by_function.get(key, 0) + 1
            return self._result(
                definition, tenant_id, "aggregated",
                entry_count=len(entries), outcome_counts=counts,
                subfunction_execution_counts=by_function,
            )

        if verb == "Failure Analysis" and definition.handler_domain == "monitoring":
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            failures = [item for item in entries if item["outcome"] == "failed"]
            return self._result(
                definition, tenant_id, "analyzed",
                failure_count=len(failures), failures=failures,
            )

        # Workflow lifecycle controls are tenant checked before any mutation.
        if verb in {"Pause Control", "Resume Control", "Cancellation"}:
            if self.omega_control_plane is None:
                raise RuntimeError("OMEGA workflow runtime is not attached")
            workflow_id = payload.get("workflow_id")
            if not isinstance(workflow_id, str) or not workflow_id.strip():
                raise ValueError("workflow_id is required")
            self.omega_control_plane.get_agent_workflow(workflow_id, tenant_id=tenant_id)
            if verb == "Pause Control":
                description = payload.get("description")
                if not isinstance(description, str) or not description.strip():
                    raise ValueError("description is required")
                result = self.omega_control_plane.pause_agent_workflow(
                    workflow_id, description, str(payload.get("severity", "high")),
                    tenant_id=tenant_id,
                )
            elif verb == "Resume Control":
                result = self.omega_control_plane.resume_agent_workflow(
                    workflow_id, tenant_id=tenant_id
                )
            else:
                result = self.omega_control_plane.cancel_agent_workflow(
                    workflow_id, tenant_id=tenant_id
                )
            return self._result(definition, tenant_id, "workflow_updated", workflow=result)

        if verb == "Dispatch" and definition.handler_domain == "workflows":
            raise ValueError(
                "workflow dispatch must use the authenticated async execution endpoint"
            )

        if verb == "Approval Gate":
            if self.omega_control_plane is None:
                raise RuntimeError("OMEGA workflow runtime is not attached")
            workflow_id = payload.get("workflow_id")
            if not isinstance(workflow_id, str) or not workflow_id.strip():
                raise ValueError("workflow_id is required")
            workflow = self.omega_control_plane.get_agent_workflow(
                workflow_id, tenant_id=tenant_id
            )
            return self._result(
                definition, tenant_id, "approval_inspected",
                workflow_id=workflow_id, workflow_status=workflow.get("status"),
                approval_required=workflow.get("status") not in {"approved", "completed"},
            )

        if verb == "Integrity Verification":
            return self._result(
                definition, tenant_id, "verified",
                integrity=self.evidence_store.verify(),
            )

        if verb == "Change Traceability":
            return self._result(
                definition, tenant_id, "retrieved",
                changes=self.store.list_changes(
                    tenant_id, definition.capability_key, payload.get("limit", 50)
                ),
            )


        # Explicit contracts for the remaining catalog actions. These operations
        # inspect real local services or persist validated tenant-owned decisions;
        # they never fabricate provider, worker, workflow, or audit activity.
        if verb == "Inventory" and definition.handler_domain == "models":
            providers = list(self.orchestrator.available_providers())
            return self._result(definition, tenant_id, "inventory_collected",
                                providers=providers, provider_count=len(providers))

        if verb == "Availability Assessment" and definition.handler_domain == "models":
            provider = payload.get("provider")
            if not isinstance(provider, str) or not provider.strip():
                raise ValueError("provider is required")
            available = provider in self.orchestrator.available_providers()
            return self._result(definition, tenant_id, "availability_assessed",
                                provider=provider, available=available)

        if verb == "Performance Snapshot" and definition.handler_domain == "models":
            providers = list(self.orchestrator.available_providers())
            return self._result(definition, tenant_id, "snapshot_collected",
                                provider_count=len(providers), providers=providers,
                                latency_measurement="not_measured")

        if verb == "Lifecycle Review" and definition.handler_domain == "models":
            routes = []
            for item in CATALOG:
                if item.handler_domain == "models":
                    state = self.store.get(tenant_id, item.capability_key)
                    if state is not None:
                        routes.append({"capability_key": item.capability_key,
                                       "state": state["state"], "revision": state["revision"]})
            return self._result(definition, tenant_id, "lifecycle_reviewed",
                                registered_provider_count=len(self.orchestrator.available_providers()),
                                tenant_routes=routes)

        if verb == "Authorization" and definition.handler_domain == "requests":
            required = payload.get("required_permissions")
            granted = payload.get("granted_permissions")
            if not isinstance(required, list) or not isinstance(granted, list):
                raise ValueError("required_permissions and granted_permissions must be lists")
            if not all(isinstance(item, str) and item for item in required + granted):
                raise ValueError("permission entries must be non-empty strings")
            missing = sorted(set(required) - set(granted))
            return self._result(definition, tenant_id, "authorization_evaluated",
                                authorized=not missing, missing_permissions=missing)

        if verb == "Outcome Recording" and definition.handler_domain == "requests":
            outcome = payload.get("outcome")
            if not isinstance(outcome, str) or not outcome.strip():
                raise ValueError("outcome is required")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "recorded", "outcome": outcome,
                 "reference": payload.get("reference")},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "outcome_recorded", state=state)

        if verb == "Parallel Evaluation" and definition.handler_domain == "collaboration":
            prompt = payload.get("prompt")
            routes = payload.get("routes")
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError("prompt is required")
            if not isinstance(routes, list) or not 2 <= len(routes) <= 8:
                raise ValueError("two to eight explicit routes are required")
            results = []
            for route in routes:
                if not isinstance(route, dict):
                    raise ValueError("each route must be an object")
                provider, model = route.get("provider"), route.get("model")
                if not isinstance(provider, str) or provider not in self.orchestrator.available_providers():
                    raise ValueError("each route must select an available provider")
                if not isinstance(model, str) or not model.strip():
                    raise ValueError("each route must select a model")
                if self.is_provider_isolated(tenant_id, provider):
                    raise ValueError("a selected provider is isolated for this tenant")
                response = self.orchestrator.generate(
                    GenerationRequest(prompt=prompt, provider=provider, model=model)
                )
                results.append({"provider": response.provider, "model": response.model,
                                "text": response.text})
            return self._result(definition, tenant_id, "parallel_evaluation_completed",
                                results=results, result_count=len(results))

        if verb == "Evidence Alignment" and definition.handler_domain == "collaboration":
            evidence_ids = payload.get("evidence_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                raise ValueError("evidence_ids must be a non-empty list")
            if not all(isinstance(item, int) and not isinstance(item, bool) for item in evidence_ids):
                raise ValueError("evidence_ids must contain integer ledger IDs")
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            indexed = {item.get("evidence_id"): item for item in entries}
            matched = [indexed[item] for item in evidence_ids if item in indexed]
            missing = [item for item in evidence_ids if item not in indexed]
            return self._result(definition, tenant_id, "evidence_aligned",
                                matched_count=len(matched), missing_ids=missing,
                                aligned=not missing)

        if verb == "Decision Recording" and definition.handler_domain == "collaboration":
            decision = payload.get("decision")
            rationale = payload.get("rationale", "")
            if not isinstance(decision, str) or not decision.strip():
                raise ValueError("decision must be explicitly supplied")
            if not isinstance(rationale, str):
                raise ValueError("rationale must be a string")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "decision_recorded", "decision": decision,
                 "rationale": rationale},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "decision_recorded", state=state)

        if verb == "Availability Check" and definition.handler_domain == "agents":
            agent_id = payload.get("agent_id")
            if not isinstance(agent_id, str) or not agent_id.strip():
                raise ValueError("agent_id is required")
            agent = next((item for item in list_agents() if item["agent_id"] == agent_id), None)
            if agent is None:
                raise KeyError("Agent is not registered")
            configured = bool(self.agent_fleet and self.agent_fleet.has_handler(agent_id))
            return self._result(definition, tenant_id, "availability_checked",
                                agent_id=agent_id, registered=True,
                                handler_configured=configured, available=configured)

        if verb == "Workload Snapshot" and definition.handler_domain == "agents":
            if self.agent_fleet is None:
                return self._result(definition, tenant_id, "unavailable",
                                    reason="agent_fleet_not_attached")
            snapshot = self.agent_fleet.status(tenant_id=tenant_id)
            return self._result(definition, tenant_id, "workload_snapshot",
                                workload=snapshot)

        if verb == "Queue Inspection" and definition.handler_domain == "tasks":
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            return self._result(definition, tenant_id, "queue_inspected",
                                tasks=tasks, task_count=len(tasks))

        if verb == "Workload Summary" and definition.handler_domain == "tasks":
            tasks = self.task_store.list_tasks(limit=500, tenant_id=tenant_id)
            counts = {}
            for task in tasks:
                status = task.get("status", "unknown")
                counts[status] = counts.get(status, 0) + 1
            return self._result(definition, tenant_id, "workload_summarized",
                                task_count=len(tasks), status_counts=counts)

        if verb == "Evaluation" and definition.handler_domain == "priority":
            priority = payload.get("priority")
            if isinstance(priority, bool) or not isinstance(priority, int):
                raise ValueError("priority must be an integer")
            minimum, maximum = payload.get("minimum", 0), payload.get("maximum", 100)
            if (isinstance(minimum, bool) or not isinstance(minimum, int)
                    or isinstance(maximum, bool) or not isinstance(maximum, int)
                    or minimum > maximum):
                raise ValueError("priority bounds must be ordered integers")
            return self._result(definition, tenant_id, "priority_evaluated",
                                priority=priority, within_policy=minimum <= priority <= maximum,
                                minimum=minimum, maximum=maximum)

        if verb == "Update" and definition.handler_domain == "priority":
            task_id, priority = payload.get("task_id"), payload.get("priority")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            if isinstance(priority, bool) or not isinstance(priority, int):
                raise ValueError("priority must be an integer")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"task_id": task_id, "priority": priority},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "priority_update_recorded",
                                task_id=task_id, previous_priority=task.get("priority"),
                                priority=priority, state=state,
                                applied_to_task=False)

        if verb == "Inspection" and definition.handler_domain == "priority":
            task_id = payload.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise ValueError("task_id is required")
            task = self.task_store.get_task(task_id, tenant_id=tenant_id)
            if task is None:
                raise KeyError("Task not found in tenant")
            dependencies = self.task_store.list_task_dependencies(task_id, tenant_id=tenant_id) or []
            return self._result(definition, tenant_id, "task_inspected",
                                task=task, dependencies=dependencies)

        if verb == "Policy Reconciliation" and definition.handler_domain == "priority":
            policy = payload.get("policy")
            if not isinstance(policy, dict) or not policy:
                raise ValueError("policy must be a non-empty object")
            state = self.store.reconcile(
                tenant_id, definition.capability_key,
                {"status": "policy_reconciled", "policy": policy},
                current["revision"] if current else 0,
            )
            return self._result(definition, tenant_id, "policy_reconciled", state=state)

        if verb == "Status Reporting" and definition.handler_domain == "monitoring":
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            integrity = self.evidence_store.verify()
            return self._result(definition, tenant_id, "status_reported",
                                evidence_count=len(entries), integrity=integrity)

        if verb == "Anomaly Inspection" and definition.handler_domain == "monitoring":
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            failures = [item for item in entries if item.get("outcome") == "failed"]
            integrity = self.evidence_store.verify()
            return self._result(definition, tenant_id, "anomalies_inspected",
                                failure_count=len(failures), failures=failures,
                                integrity_valid=integrity.get("valid", False))

        if verb == "Readiness Assessment" and definition.handler_domain == "monitoring":
            integrity = self.evidence_store.verify()
            return self._result(definition, tenant_id, "readiness_assessed",
                                evidence_integrity_valid=integrity.get("valid", False),
                                provider_count=len(self.orchestrator.available_providers()),
                                ready=bool(integrity.get("valid", False)
                                           and self.orchestrator.available_providers()))

        if verb == "Oversight Reporting" and definition.handler_domain == "monitoring":
            entries = self.evidence_store.list(tenant_id=tenant_id, limit=500)
            counts = {}
            for entry in entries:
                outcome = entry.get("outcome", "unknown")
                counts[outcome] = counts.get(outcome, 0) + 1
            integrity = self.evidence_store.verify()
            return self._result(definition, tenant_id, "oversight_reported",
                                evidence_count=len(entries), outcome_counts=counts,
                                integrity=integrity)

        raise RuntimeError(
            f"No executable contract is registered for capability action {verb!r} "
            f"({definition.capability_key})"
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
