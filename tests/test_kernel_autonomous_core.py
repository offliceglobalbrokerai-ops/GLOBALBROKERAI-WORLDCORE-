"""Tests for bounded, authorization-gated autonomous orchestration."""
import hashlib
import json

import pytest

from worldcore.kernel.autonomous_core import (
    AutonomousCore, AutonomousPlanError, WorkItem, WorkPlan,
)


def _core(allowed=True):
    core = AutonomousCore(authorize=lambda tenant, task, handler, payload: allowed)
    core.register_handler("echo", lambda payload: {"value": payload["value"]})
    return core


def test_executes_dependency_graph_in_stable_topological_order():
    calls = []
    core = AutonomousCore(
        authorize=lambda tenant, task, handler, payload: True,
    )
    core.register_handler("record", lambda payload: calls.append(payload["name"]) or {"ok": True})
    plan = WorkPlan("plan-1", "tenant-1", (
        WorkItem("c", "record", {"name": "c"}, ("b",)),
        WorkItem("b", "record", {"name": "b"}, ("a",)),
        WorkItem("a", "record", {"name": "a"}),
    ))
    report = core.execute(plan)
    assert calls == ["a", "b", "c"]
    assert report["status"] == "succeeded"
    assert report["order"] == ["a", "b", "c"]
    assert len(report["report_sha256"]) == 64


def test_denial_blocks_dependents_but_allows_independent_work():
    calls = []
    core = AutonomousCore(
        authorize=lambda tenant, task, handler, payload: task != "a",
    )
    core.register_handler("record", lambda payload: calls.append(payload["name"]) or {"ok": True})
    report = core.execute(WorkPlan("p", "t", (
        WorkItem("a", "record", {"name": "a"}),
        WorkItem("b", "record", {"name": "b"}, ("a",)),
        WorkItem("c", "record", {"name": "c"}),
    )))
    assert calls == ["c"]
    assert report["results"]["a"]["status"] == "denied"
    assert report["results"]["b"]["status"] == "blocked"
    assert report["results"]["c"]["status"] == "succeeded"
    assert report["status"] == "partial"


def test_handler_failure_blocks_dependents_and_does_not_hide_error_type():
    core = AutonomousCore(authorize=lambda *args: True)
    core.register_handler("fail", lambda payload: (_ for _ in ()).throw(RuntimeError("secret")))
    core.register_handler("ok", lambda payload: {"ok": True})
    report = core.execute(WorkPlan("p", "t", (
        WorkItem("a", "fail", {}),
        WorkItem("b", "ok", {}, ("a",)),
    )))
    assert report["results"]["a"] == {"status": "failed", "error_type": "RuntimeError"}
    assert report["results"]["b"]["status"] == "blocked"


@pytest.mark.parametrize("items", [
    (WorkItem("a", "echo", {}, ("b",)), WorkItem("b", "echo", {}, ("a",))),
    (WorkItem("a", "echo", {}, ("missing",)),),
    (WorkItem("a", "not-registered", {}),),
    (WorkItem("a", "echo", {}), WorkItem("a", "echo", {})),
])
def test_invalid_plans_are_rejected_before_execution(items):
    core = _core()
    with pytest.raises(AutonomousPlanError):
        core.execute(WorkPlan("p", "t", items))


def test_non_json_payload_is_rejected_before_execution():
    core = _core()
    with pytest.raises(AutonomousPlanError):
        core.execute(WorkPlan("p", "t", (WorkItem("a", "echo", {"bad": object()}),)))


def test_handler_output_must_be_json_mapping():
    core = AutonomousCore(authorize=lambda *args: True)
    core.register_handler("bad", lambda payload: {"bad": object()})
    report = core.execute(WorkPlan("p", "t", (WorkItem("a", "bad", {}),)))
    assert report["results"]["a"]["status"] == "failed"


def test_plan_limit_is_enforced():
    core = AutonomousCore(authorize=lambda *args: True, max_tasks=1)
    core.register_handler("echo", lambda payload: {"ok": True})
    with pytest.raises(AutonomousPlanError, match="max_tasks"):
        core.execute(WorkPlan("p", "t", (
            WorkItem("a", "echo", {}),
            WorkItem("b", "echo", {}),
        )))


def test_report_digest_is_reproducible():
    core = _core()
    report = core.execute(WorkPlan("p", "t", (WorkItem("a", "echo", {"value": 7}),)))
    body = dict(report)
    digest = body.pop("report_sha256")
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == digest
