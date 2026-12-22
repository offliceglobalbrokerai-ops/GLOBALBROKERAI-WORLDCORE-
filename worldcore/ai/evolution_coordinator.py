"""Bounded multi-role experiment planning over AI CORE ONE.

The coordinator schedules only trusted, pre-registered handlers. Plan payloads are
structured data; generated source, shell commands and automatic source-control
operations are deliberately outside this component.
"""
from __future__ import annotations

import json
from concurrent.futures import Future
from dataclasses import dataclass
from threading import RLock
from typing import Any, Callable, Mapping
from uuid import uuid4

from worldcore.ai.core_one import AICoreOne, TaskReceipt
from worldcore.ai.evolution_ledger import EvolutionLedger, Experiment
from worldcore.ai.evolution_task_journal import EvolutionTaskJournal
from worldcore.ai.result_verifier import (
    AgentReview,
    AgentResultVerifier,
    VerificationReport,
)


ROLE_DESCRIPTIONS = {
    "hypothesis": "Check whether the proposed change is falsifiable and measurable.",
    "candidate_design": "Describe a bounded candidate approach; do not execute generated code.",
    "independent_review": "Review assumptions, compatibility and likely regressions independently.",
    "security_review": "Identify trust-boundary, privacy and resource-exhaustion risks.",
    "replication_plan": "Specify how an independent run can reproduce the same workload.",
}


@dataclass(frozen=True)
class EvolutionTask:
    task_id: str
    role: str
    run_id: str
    capability: str
    payload_json: str

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)


@dataclass(frozen=True)
class EvolutionPlan:
    plan_id: str
    owner_id: str
    experiment: Experiment
    tasks: tuple[EvolutionTask, ...]


@dataclass(frozen=True)
class ScheduledEvolutionTask:
    task: EvolutionTask
    receipt: TaskReceipt
    future: Future[Any]


class EvolutionCoordinator:
    """Create owner-scoped plans and schedule five trusted research roles."""

    def __init__(
        self,
        core: AICoreOne,
        ledger: EvolutionLedger,
        *,
        handlers: Mapping[str, Callable[[Mapping[str, Any]], Any]],
        max_workers: int = 2,
        max_pending: int = 10,
        journal: EvolutionTaskJournal | None = None,
    ) -> None:
        if not isinstance(core, AICoreOne):
            raise TypeError("core must be an AICoreOne instance")
        if not isinstance(ledger, EvolutionLedger):
            raise TypeError("ledger must be an EvolutionLedger instance")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        if (
            isinstance(max_pending, bool)
            or not isinstance(max_pending, int)
            or max_pending < max_workers
        ):
            raise ValueError("max_pending must be an integer >= max_workers")
        if not isinstance(handlers, Mapping) or set(handlers) != set(ROLE_DESCRIPTIONS):
            raise ValueError("handlers must provide exactly the five declared evolution roles")
        if any(not callable(handler) for handler in handlers.values()):
            raise TypeError("every role handler must be callable trusted application code")
        if max_workers > core.max_workers:
            raise ValueError("coordinator workers cannot exceed the AI CORE ONE limit")

        self.core = core
        self.ledger = ledger
        self.result_verifier = AgentResultVerifier()
        if journal is not None and not isinstance(journal, EvolutionTaskJournal):
            raise TypeError("journal must be an EvolutionTaskJournal instance")
        self.journal = journal or EvolutionTaskJournal(ledger.database_path + ".tasks")
        self._lock = RLock()
        self._issued: dict[str, EvolutionPlan] = {}
        self._scheduled: set[str] = set()
        self.node = core.create_virtual_node(
            host_id="evolution-coordinator",
            capabilities=tuple(ROLE_DESCRIPTIONS),
            max_workers=max_workers,
            max_pending=max_pending,
        )
        for role, handler in handlers.items():
            core.register_handler(self.node.node_id, role, handler)

    def create_plan(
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
        context: Mapping[str, Any] | None = None,
    ) -> EvolutionPlan:
        """Create an evidence-ledger experiment and five unique structured tasks."""
        if context is None:
            context_data: dict[str, Any] = {}
        elif not isinstance(context, Mapping):
            raise TypeError("context must be a mapping")
        else:
            try:
                context_data = json.loads(json.dumps(
                    dict(context), ensure_ascii=False, sort_keys=True, allow_nan=False
                ))
            except (TypeError, ValueError) as exc:
                raise ValueError("context must contain finite JSON-compatible data") from exc
        if len(context_data) > 64:
            raise ValueError("context may contain at most 64 top-level fields")

        experiment = self.ledger.create_experiment(
            owner_id=owner_id,
            component=component,
            hypothesis=hypothesis,
            baseline_commit=baseline_commit,
            candidate_ref=candidate_ref,
            target_metric=target_metric,
            direction=direction,
            minimum_improvement_pct=minimum_improvement_pct,
        )
        plan_id = str(uuid4())
        tasks = []
        for role, description in ROLE_DESCRIPTIONS.items():
            task_id = str(uuid4())
            run_id = str(uuid4())
            payload = {
                "schema_version": 1,
                "plan_id": plan_id,
                "task_id": task_id,
                "run_id": run_id,
                "experiment_id": experiment.experiment_id,
                "owner_id": experiment.owner_id,
                "component": experiment.component,
                "hypothesis": experiment.hypothesis,
                "baseline_commit": experiment.baseline_commit,
                "candidate_ref": experiment.candidate_ref,
                "target_metric": experiment.target_metric,
                "direction": experiment.direction,
                "role": role,
                "role_objective": description,
                "context": context_data,
                "execute_generated_code": False,
                "modify_source_control": False,
            }
            tasks.append(EvolutionTask(
                task_id=task_id,
                role=role,
                run_id=run_id,
                capability=role,
                payload_json=json.dumps(
                    payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                    allow_nan=False,
                ),
            ))
        plan = EvolutionPlan(plan_id, experiment.owner_id, experiment, tuple(tasks))
        self.journal.register_plan(plan_id=plan_id, owner_id=plan.owner_id, tasks=plan.tasks)
        with self._lock:
            self._issued[plan_id] = plan
        return plan

    def restore_plan(self, plan_id: str, *, owner_id: str) -> EvolutionPlan:
        """Rebuild a persisted plan after restart using journal and ledger records."""
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise ValueError("plan_id must be a non-empty string")
        if not isinstance(owner_id, str) or not owner_id.strip():
            raise ValueError("owner_id must be a non-empty string")
        rows = self.journal.list_tasks(plan_id, owner_id=owner_id)
        if not rows:
            raise KeyError("plan not found")
        if len(rows) != len(ROLE_DESCRIPTIONS):
            raise ValueError("persisted plan has an incomplete role set")
        by_role = {item.role: item for item in rows}
        if len(by_role) != len(ROLE_DESCRIPTIONS) or set(by_role) != set(ROLE_DESCRIPTIONS):
            raise ValueError("persisted plan has an invalid role set")
        experiment_ids = set()
        tasks = []
        for role in ROLE_DESCRIPTIONS:
            item = by_role[role]
            payload = item.payload
            if (
                payload.get("schema_version") != 1
                or payload.get("plan_id") != plan_id
                or payload.get("task_id") != item.task_id
                or payload.get("run_id") != item.run_id
                or payload.get("owner_id") != owner_id
                or payload.get("role") != role
                or item.capability != role
                or payload.get("execute_generated_code") is not False
                or payload.get("modify_source_control") is not False
            ):
                raise ValueError("persisted task payload failed integrity validation")
            experiment_id = payload.get("experiment_id")
            if not isinstance(experiment_id, str) or not experiment_id:
                raise ValueError("persisted task has no experiment reference")
            experiment_ids.add(experiment_id)
            tasks.append(EvolutionTask(
                task_id=item.task_id, role=role, run_id=item.run_id,
                capability=item.capability,
                payload_json=json.dumps(
                    payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                    allow_nan=False,
                ),
            ))
        if len(experiment_ids) != 1:
            raise ValueError("persisted tasks reference multiple experiments")
        experiment = self.ledger.get_experiment(
            next(iter(experiment_ids)), owner_id=owner_id
        )
        if experiment is None:
            raise KeyError("linked experiment not found")
        for task in tasks:
            payload = task.payload
            if (
                payload.get("component") != experiment.component
                or payload.get("hypothesis") != experiment.hypothesis
                or payload.get("baseline_commit") != experiment.baseline_commit
                or payload.get("candidate_ref") != experiment.candidate_ref
                or payload.get("target_metric") != experiment.target_metric
                or payload.get("direction") != experiment.direction
            ):
                raise ValueError("persisted task does not match its ledger experiment")
        plan = EvolutionPlan(plan_id, owner_id, experiment, tuple(tasks))
        with self._lock:
            existing = self._issued.get(plan_id)
            if existing is not None and existing != plan:
                raise ValueError("restored plan conflicts with an in-memory plan")
            self._issued[plan_id] = plan
        return plan

    def schedule(self, plan: EvolutionPlan, *, owner_id: str) -> tuple[ScheduledEvolutionTask, ...]:
        """Schedule a plan once; returned futures expose each trusted role result."""
        if not isinstance(plan, EvolutionPlan):
            raise TypeError("plan must be an EvolutionPlan")
        if not isinstance(owner_id, str) or owner_id != plan.owner_id:
            raise PermissionError("plan owner mismatch")
        with self._lock:
            issued = self._issued.get(plan.plan_id)
            if issued != plan:
                raise ValueError("plan was not issued by this coordinator")
            if plan.plan_id in self._scheduled:
                raise ValueError("plan has already been scheduled")
            self._scheduled.add(plan.plan_id)
        scheduled = []
        try:
            for task in plan.tasks:
                self.journal.claim(task.task_id, owner_id=owner_id)
                try:
                    receipt, future = self.core.submit(
                        task.capability, task.payload, node_id=self.node.node_id
                    )
                except Exception as exc:
                    self.journal.fail(
                        task.task_id, owner_id=owner_id,
                        error=f"submission failed: {type(exc).__name__}: {exc}",
                    )
                    raise
                future.add_done_callback(
                    lambda done, selected=task: self._persist_task_result(
                        selected, owner_id, done
                    )
                )
                scheduled.append(ScheduledEvolutionTask(task, receipt, future))
        except Exception:
            # Partial submissions cannot safely be replayed as a new batch.
            # Keep the plan consumed and surface the original scheduling error.
            raise
        return tuple(scheduled)


    def _persist_task_result(
        self, task: EvolutionTask, owner_id: str, future: Future[Any]
    ) -> None:
        """Persist a bounded JSON result or a bounded failure record."""
        try:
            result = future.result()
            self.journal.complete(task.task_id, owner_id=owner_id, result=result)
        except Exception as exc:
            self.journal.fail(
                task.task_id,
                owner_id=owner_id,
                error=f"{type(exc).__name__}: {exc}",
            )


    def verify_candidate_result(
        self,
        *,
        producer_id: str,
        result: Any,
        reviews: tuple[AgentReview, ...] | list[AgentReview],
        required_reviewers: int = 2,
    ) -> VerificationReport:
        """Gate a candidate result on independent evidence before downstream use.

        This method does not publish, merge, or execute a candidate. Callers must
        require report.verified before accepting the result into a later workflow.
        """
        return self.result_verifier.verify(
            producer_id=producer_id,
            result=result,
            reviews=reviews,
            required_reviewers=required_reviewers,
        )

    def task_status(self, plan_id: str, *, owner_id: str):
        """Return persisted task states for an owner-scoped plan."""
        return self.journal.list_tasks(plan_id, owner_id=owner_id)

    def recover_interrupted(
        self, plan_id: str, *, owner_id: str, confirm_at_least_once: bool = False
    ):
        """Explicitly requeue tasks left running by a prior process interruption."""
        return self.journal.recover_interrupted(
            plan_id,
            owner_id=owner_id,
            confirm_at_least_once=confirm_at_least_once,
        )



    def retry_failed(
        self, plan_id: str, *, owner_id: str, confirm_at_least_once: bool = False
    ) -> tuple[ScheduledEvolutionTask, ...]:
        """Explicitly requeue failed roles and resume them with at-least-once semantics."""
        self.journal.retry_failed(
            plan_id, owner_id=owner_id,
            confirm_at_least_once=confirm_at_least_once,
        )
        plan = self.restore_plan(plan_id, owner_id=owner_id)
        return self.resume_pending(plan, owner_id=owner_id)

    def resume_pending(
        self, plan: EvolutionPlan, *, owner_id: str
    ) -> tuple[ScheduledEvolutionTask, ...]:
        """Submit only journal-pending tasks from an already issued plan."""
        if not isinstance(plan, EvolutionPlan):
            raise TypeError("plan must be an EvolutionPlan")
        if not isinstance(owner_id, str) or owner_id != plan.owner_id:
            raise PermissionError("plan owner mismatch")
        with self._lock:
            if self._issued.get(plan.plan_id) != plan:
                raise ValueError("plan was not issued by this coordinator")
        states = self.journal.list_tasks(plan.plan_id, owner_id=owner_id)
        pending_ids = {item.task_id for item in states if item.status == "pending"}
        resumed = []
        for task in plan.tasks:
            if task.task_id not in pending_ids:
                continue
            self.journal.claim(task.task_id, owner_id=owner_id)
            try:
                receipt, future = self.core.submit(
                    task.capability, task.payload, node_id=self.node.node_id
                )
            except Exception as exc:
                self.journal.fail(
                    task.task_id,
                    owner_id=owner_id,
                    error=f"resubmission failed: {type(exc).__name__}: {exc}",
                )
                raise
            future.add_done_callback(
                lambda done, selected=task: self._persist_task_result(
                    selected, owner_id, done
                )
            )
            resumed.append(ScheduledEvolutionTask(task, receipt, future))
        return tuple(resumed)
