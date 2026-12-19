"""Bounded, policy-gated orchestration for deterministic kernel work plans.

This module coordinates registered handlers; it does not generate code, grant
capabilities, or execute untrusted plugin code. Handlers must delegate risky
work to the kernel execution gateway and its configured sandbox.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class AutonomousPlanError(ValueError):
    """A work plan is malformed, ambiguous, or exceeds configured limits."""


class AutonomousAuthorizationError(PermissionError):
    """A work item was not explicitly authorized."""


@dataclass(frozen=True)
class WorkItem:
    """One bounded unit of work in a dependency-aware plan."""

    task_id: str
    handler: str
    payload: Mapping[str, Any]
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkPlan:
    """Immutable ordered work plan with an explicit tenant and plan identity."""

    plan_id: str
    tenant_id: str
    items: tuple[WorkItem, ...]


def _canonical_json(value: object) -> str:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise AutonomousPlanError("payloads must contain finite JSON-compatible data") from exc


class AutonomousCore:
    """Sequential, bounded DAG executor with fail-closed per-task authorization.

    The authorization callback receives (tenant_id, task_id, handler, payload)
    and must return exactly True. A false or exceptional decision prevents that
    handler from running. Handlers are trusted application code, not plugins.
    """

    def __init__(
        self,
        *,
        authorize: Callable[[str, str, str, Mapping[str, Any]], bool],
        max_tasks: int = 128,
    ) -> None:
        if not callable(authorize):
            raise TypeError("an explicit authorization callback is required")
        if isinstance(max_tasks, bool) or not isinstance(max_tasks, int) or max_tasks <= 0:
            raise ValueError("max_tasks must be a positive integer")
        self._authorize = authorize
        self.max_tasks = max_tasks
        self._handlers: dict[str, Callable[[Mapping[str, Any]], Mapping[str, Any]]] = {}

    def register_handler(
        self, name: str, handler: Callable[[Mapping[str, Any]], Mapping[str, Any]]
    ) -> None:
        if not isinstance(name, str) or not _ID.fullmatch(name):
            raise ValueError("handler name must be a canonical identifier")
        if not callable(handler):
            raise TypeError("handler must be callable")
        if name in self._handlers:
            raise ValueError(f"handler already registered: {name}")
        self._handlers[name] = handler

    def _validate(self, plan: WorkPlan) -> tuple[dict[str, WorkItem], tuple[str, ...]]:
        if not isinstance(plan, WorkPlan):
            raise TypeError("plan must be a WorkPlan")
        for field in ("plan_id", "tenant_id"):
            value = getattr(plan, field)
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise AutonomousPlanError(f"{field} must be a canonical identifier")
        if not isinstance(plan.items, tuple) or not plan.items:
            raise AutonomousPlanError("plan must contain at least one work item")
        if len(plan.items) > self.max_tasks:
            raise AutonomousPlanError("plan exceeds max_tasks")

        items: dict[str, WorkItem] = {}
        for item in plan.items:
            if not isinstance(item, WorkItem):
                raise AutonomousPlanError("all plan items must be WorkItem instances")
            if not isinstance(item.task_id, str) or not _ID.fullmatch(item.task_id):
                raise AutonomousPlanError("task_id must be a canonical identifier")
            if item.task_id in items:
                raise AutonomousPlanError(f"duplicate task_id: {item.task_id}")
            if not isinstance(item.handler, str) or item.handler not in self._handlers:
                raise AutonomousPlanError(f"unknown handler for task {item.task_id}")
            if not isinstance(item.payload, Mapping):
                raise AutonomousPlanError("task payload must be a mapping")
            _canonical_json(dict(item.payload))
            if (not isinstance(item.depends_on, tuple)
                    or len(set(item.depends_on)) != len(item.depends_on)
                    or any(not isinstance(dep, str) or not _ID.fullmatch(dep)
                           for dep in item.depends_on)):
                raise AutonomousPlanError("depends_on must be a tuple of unique task IDs")
            items[item.task_id] = item

        for item in items.values():
            missing = set(item.depends_on) - items.keys()
            if missing:
                raise AutonomousPlanError(
                    f"task {item.task_id} has unknown dependencies: {', '.join(sorted(missing))}"
                )

        # Stable topological ordering; reject cycles before any handler can run.
        pending = set(items)
        completed: set[str] = set()
        ordered: list[str] = []
        while pending:
            ready = sorted(
                task_id for task_id in pending
                if set(items[task_id].depends_on) <= completed
            )
            if not ready:
                raise AutonomousPlanError("work plan contains a dependency cycle")
            ordered.extend(ready)
            completed.update(ready)
            pending.difference_update(ready)
        return items, tuple(ordered)

    def execute(self, plan: WorkPlan) -> dict[str, Any]:
        """Validate the complete plan, then execute authorized ready tasks once."""
        items, order = self._validate(plan)
        results: dict[str, dict[str, Any]] = {}
        failed: set[str] = set()
        blocked: set[str] = set()

        for task_id in order:
            item = items[task_id]
            if any(dep in failed or dep in blocked for dep in item.depends_on):
                blocked.add(task_id)
                results[task_id] = {"status": "blocked", "reason": "dependency_not_succeeded"}
                continue
            try:
                allowed = self._authorize(
                    plan.tenant_id, item.task_id, item.handler, dict(item.payload)
                )
            except Exception:
                allowed = False
            if allowed is not True:
                failed.add(task_id)
                results[task_id] = {"status": "denied", "reason": "authorization_not_granted"}
                continue
            try:
                output = self._handlers[item.handler](dict(item.payload))
                if not isinstance(output, Mapping):
                    raise TypeError("handler output must be a mapping")
                safe_output = dict(output)
                _canonical_json(safe_output)
            except Exception as exc:
                failed.add(task_id)
                results[task_id] = {
                    "status": "failed", "error_type": type(exc).__name__,
                }
                continue
            results[task_id] = {"status": "succeeded", "output": safe_output}

        body = {
            "schema_version": 1,
            "plan_id": plan.plan_id,
            "tenant_id": plan.tenant_id,
            "plan_sha256": hashlib.sha256(_canonical_json({
                "plan_id": plan.plan_id,
                "tenant_id": plan.tenant_id,
                "items": [
                    {"task_id": item.task_id, "handler": item.handler,
                     "payload": dict(item.payload), "depends_on": list(item.depends_on)}
                    for item in plan.items
                ],
            }).encode("utf-8")).hexdigest(),
            "order": list(order),
            "results": results,
            "status": (
                "succeeded" if all(r["status"] == "succeeded" for r in results.values())
                else "partial" if any(r["status"] == "succeeded" for r in results.values())
                else "failed"
            ),
        }
        body["report_sha256"] = hashlib.sha256(
            _canonical_json(body).encode("utf-8")
        ).hexdigest()
        return body
