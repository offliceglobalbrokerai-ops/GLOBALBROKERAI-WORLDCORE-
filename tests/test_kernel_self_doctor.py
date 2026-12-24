"""Self-Doctor and approval-gated Repair Planner regression tests."""
import pytest

from worldcore.kernel import Kernel
from worldcore.kernel.repair_planner import (
    RepairApprovalError,
    RepairExecutor,
    RepairOperation,
    RepairOperationError,
    RepairPlanner,
    RepairProposal,
)
from worldcore.kernel.self_doctor import KernelSelfDoctor


def test_self_doctor_is_read_only_and_returns_stable_findings(tmp_path):
    kernel = Kernel(tmp_path / "doctor.sqlite3")
    before = kernel.list_events()
    doctor = KernelSelfDoctor(kernel)
    first = doctor.diagnose()
    second = doctor.diagnose()
    assert first["diagnostic_mode"] == "read_only"
    assert first["findings"] == second["findings"]
    assert kernel.list_events() == before


def test_self_doctor_identifies_metadata_only_execution_as_info(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", raising=False)
    report = KernelSelfDoctor(Kernel(tmp_path / "doctor.sqlite3")).diagnose()
    execution = next(
        item for item in report["findings"] if item["component"] == "execution"
    )
    assert execution["severity"] == "info"
    assert "disabled" in execution["title"].lower()


def test_planner_rejects_unregistered_operation():
    planner = RepairPlanner()
    with pytest.raises(RepairOperationError, match="not allow-listed"):
        planner.build_plan(
            [{"finding_id": "f1"}],
            [RepairProposal("f1", "shell.exec", "run command", "high", False)],
        )


def test_planner_rejects_mismatched_risk_and_unknown_finding():
    operation = RepairOperation(
        "cache.clear", "low", True, lambda p: p,
        lambda _r: None, lambda _r: True,
    )
    planner = RepairPlanner({"cache.clear": operation})
    with pytest.raises(RepairOperationError, match="risk/reversibility"):
        planner.build_plan(
            [{"finding_id": "f1"}],
            [RepairProposal("f1", "cache.clear", "clear cache", "high", True)],
        )
    with pytest.raises(RepairOperationError, match="unknown finding"):
        planner.build_plan(
            [],
            [RepairProposal("f1", "cache.clear", "clear cache", "low", True)],
        )


def test_plan_requires_explicit_approval_and_valid_token():
    state = {"value": "before"}
    operation = RepairOperation(
        "set.value", "low", True,
        lambda p: (state.update(value=p["value"]) or "before"),
        lambda old: state.update(value=old),
        lambda _result: state["value"] == "after",
    )
    planner = RepairPlanner({"set.value": operation})
    plan = planner.build_plan(
        [{"finding_id": "f1"}],
        [RepairProposal("f1", "set.value", "change value", "low", True, {"value": "after"})],
    )
    executor = RepairExecutor({"set.value": operation})
    token = executor.stage(plan)
    with pytest.raises(RepairApprovalError):
        executor.execute(plan.plan_id)
    with pytest.raises(RepairApprovalError):
        executor.approve(plan.plan_id, "wrong", approved_by="operator")
    executor.approve(plan.plan_id, token, approved_by="operator")
    assert executor.execute(plan.plan_id)["status"] == "succeeded"
    assert state["value"] == "after"


def test_failed_postcondition_rolls_back_operation():
    state = {"value": "before"}
    operation = RepairOperation(
        "set.value", "low", True,
        lambda _p: (state.update(value="after") or "before"),
        lambda old: state.update(value=old),
        lambda _result: False,
    )
    planner = RepairPlanner({"set.value": operation})
    plan = planner.build_plan(
        [{"finding_id": "f1"}],
        [RepairProposal("f1", "set.value", "change", "low", True)],
    )
    executor = RepairExecutor({"set.value": operation})
    token = executor.stage(plan)
    executor.approve(plan.plan_id, token, approved_by="operator")
    with pytest.raises(RepairOperationError, match="postcondition"):
        executor.execute(plan.plan_id)
    assert state["value"] == "before"


def test_explicit_rollback_runs_in_reverse_order():
    state = []
    def make_operation(name):
        return RepairOperation(
            name, "low", True,
            lambda _p: (state.append(name) or name),
            lambda result: state.remove(result),
            lambda _result: True,
        )
    operations = {name: make_operation(name) for name in ("first", "second")}
    planner = RepairPlanner(operations)
    plan = planner.build_plan(
        [{"finding_id": "a"}, {"finding_id": "b"}],
        [
            RepairProposal("a", "first", "first", "low", True),
            RepairProposal("b", "second", "second", "low", True),
        ],
    )
    executor = RepairExecutor(operations)
    token = executor.stage(plan)
    executor.approve(plan.plan_id, token, approved_by="operator")
    executor.execute(plan.plan_id)
    assert state == ["first", "second"]
    assert executor.rollback(plan.plan_id)["status"] == "rolled_back"
    assert state == []


def test_reversible_operation_requires_rollback_handler():
    planner = RepairPlanner()
    with pytest.raises(ValueError, match="rollback"):
        planner.register_operation(
            RepairOperation("unsafe", "low", True, lambda _p: None, None, lambda _r: True)
        )


def test_plan_rejects_non_json_parameters():
    operation = RepairOperation("op", "low", True, lambda p: p, lambda _r: None, lambda _r: True)
    planner = RepairPlanner({"op": operation})
    with pytest.raises(RepairOperationError, match="finite JSON"):
        planner.build_plan(
            [{"finding_id": "f"}],
            [RepairProposal("f", "op", "bad", "low", True, {"bad": float("nan")})],
        )


def test_kernel_exposes_self_doctor_and_audited_repair_executor(tmp_path):
    kernel = Kernel(tmp_path / "integrated-doctor.sqlite3")
    assert kernel.self_doctor.diagnose()["diagnostic_mode"] == "read_only"

    state = {"value": "before"}
    operation = RepairOperation(
        "integrated.set", "low", True,
        lambda _p: (state.update(value="after") or "before"),
        lambda old: state.update(value=old),
        lambda _result: state["value"] == "after",
    )
    kernel.register_repair_operation(operation)
    finding = {"finding_id": "integration-finding"}
    plan = kernel.repair_planner.build_plan(
        [finding],
        [RepairProposal("integration-finding", "integrated.set", "set value", "low", True)],
    )
    token = kernel.repair_executor.stage(plan)
    kernel.repair_executor.approve(plan.plan_id, token, approved_by="test-operator")
    assert kernel.repair_executor.execute(plan.plan_id)["status"] == "succeeded"
    names = [item["name"] for item in kernel.list_events()]
    assert "kernel.repair.plan_staged" in names
    assert "kernel.repair.approved" in names
    assert "kernel.repair.operation_succeeded" in names


def test_repair_approval_fails_closed_when_audit_write_fails():
    operation = RepairOperation(
        "op", "low", True, lambda _p: None,
        lambda _r: None, lambda _r: True,
    )
    planner = RepairPlanner({"op": operation})
    plan = planner.build_plan(
        [{"finding_id": "f"}],
        [RepairProposal("f", "op", "safe op", "low", True)],
    )
    def fail_approval_audit(event, _payload):
        if event == "kernel.repair.approved":
            raise OSError("audit unavailable")

    executor = RepairExecutor({"op": operation}, audit=fail_approval_audit)
    token = executor.stage(plan)
    with pytest.raises(OSError, match="audit unavailable"):
        executor.approve(plan.plan_id, token, approved_by="operator")
    with pytest.raises(RepairApprovalError):
        executor.execute(plan.plan_id)


def test_failed_plan_reports_irreversible_operations_as_partial():
    state = []
    irreversible = RepairOperation(
        "irreversible", "low", False,
        lambda _p: (state.append("committed") or "committed"),
        None, lambda _result: True,
    )
    failing = RepairOperation(
        "failing", "low", True,
        lambda _p: (_ for _ in ()).throw(RuntimeError("apply failed")),
        lambda _result: None, lambda _result: True,
    )
    planner = RepairPlanner({"irreversible": irreversible, "failing": failing})
    plan = planner.build_plan(
        [{"finding_id": "a"}, {"finding_id": "b"}],
        [
            RepairProposal("a", "irreversible", "external action", "low", False),
            RepairProposal("b", "failing", "failure", "low", True),
        ],
    )
    executor = RepairExecutor({"irreversible": irreversible, "failing": failing})
    token = executor.stage(plan)
    executor.approve(plan.plan_id, token, approved_by="operator")
    with pytest.raises(RuntimeError, match="apply failed"):
        executor.execute(plan.plan_id)
    result = executor.rollback(plan.plan_id)
    assert state == ["committed"]
    assert result["status"] == "partially_rolled_back"
    assert result["not_rolled_back"] == 1


def test_rollback_failure_is_recorded_and_can_be_retried():
    state = []
    fail_once = {"enabled": True}

    def rollback_second(result):
        if fail_once["enabled"]:
            fail_once["enabled"] = False
            raise OSError("temporary rollback failure")
        state.remove(result)

    first = RepairOperation(
        "first", "low", True,
        lambda _p: (state.append("first") or "first"),
        lambda result: state.remove(result),
        lambda _result: True,
    )
    second = RepairOperation(
        "second", "low", True,
        lambda _p: (state.append("second") or "second"),
        rollback_second,
        lambda _result: True,
    )
    third = RepairOperation(
        "third", "low", True,
        lambda _p: (_ for _ in ()).throw(RuntimeError("trigger rollback")),
        lambda _result: None,
        lambda _result: True,
    )
    operations = {item.name: item for item in (first, second, third)}
    planner = RepairPlanner(operations)
    plan = planner.build_plan(
        [{"finding_id": key} for key in ("a", "b", "c")],
        [
            RepairProposal("a", "first", "first", "low", True),
            RepairProposal("b", "second", "second", "low", True),
            RepairProposal("c", "third", "third", "low", True),
        ],
    )
    executor = RepairExecutor(operations)
    token = executor.stage(plan)
    executor.approve(plan.plan_id, token, approved_by="operator")
    with pytest.raises(RepairOperationError, match="rollback handler"):
        executor.execute(plan.plan_id)
    assert state == ["first", "second"]
    result = executor.rollback(plan.plan_id)
    assert result["status"] == "rolled_back"
    assert state == []
