import pytest

from worldcore.kernel.self_repair import SelfRepairEngine, SelfRepairError


def test_classifies_test_failure_and_proposes_reviewable_repair():
    report = SelfRepairEngine().report("FAILED tests/test_x.py::test_case - AssertionError")
    assert report["mode"] == "offline_diagnostic_planning"
    assert report["plans"][0]["category"] == "test_assertion"
    assert report["plans"][0]["requires_human_approval"] is True
    assert report["plans"][0]["auto_applicable"] is False


def test_classifies_policy_and_integrity_issues_separately():
    engine = SelfRepairEngine()
    policy = engine.analyze("PermissionError: not authorized")[0]
    integrity = engine.analyze("invalid signature for artifact")[0]
    assert policy.category == "permission_or_policy"
    assert integrity.category == "security_or_integrity"
    assert integrity.severity == "critical"
    assert integrity.status == "security_review_required"


def test_unknown_diagnostic_requires_manual_triage():
    plan = SelfRepairEngine().analyze("unrecognized failure text")[0]
    assert plan.category == "unknown"
    assert plan.requires_human_approval is True


def test_rejects_empty_or_oversized_input():
    engine = SelfRepairEngine()
    with pytest.raises(SelfRepairError):
        engine.analyze("   ")
    with pytest.raises(SelfRepairError):
        engine.analyze("x" * (engine.MAX_INPUT_CHARS + 1))


def test_repair_engine_never_executes_or_edits():
    report = SelfRepairEngine().report("ModuleNotFoundError: no module named example")
    assert report["automatic_file_changes"] is False
    assert report["command_execution"] is False
    assert report["network_access"] is False
    assert report["paid_dependencies"] is False


def test_fingerprint_is_deterministic():
    engine = SelfRepairEngine()
    first = engine.analyze("AssertionError: expected 1")[0]
    second = engine.analyze("AssertionError: expected 1")[0]
    assert first.fingerprint == second.fingerprint
