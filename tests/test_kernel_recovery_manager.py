"""Read-only recovery assessment tests for OMNIOGEN Kernel."""
import pytest

from worldcore.kernel import Kernel


def test_recovery_assessment_is_read_only_on_healthy_kernel(tmp_path):
    kernel = Kernel(tmp_path / "recovery-read-only.sqlite3")
    events_before = kernel.list_events()
    audit_before = kernel.audit_integrity()
    plans_before = kernel.store.list_repair_plans()
    counts_before = kernel.store.execution_status_counts()

    assessment = kernel.recovery_manager.assess(
        as_of="2026-12-24T12:00:00+00:00",
    )

    assert assessment["status"] == "clear"
    assert assessment["read_only"] is True
    assert assessment["consistency"] == "best_effort_non_atomic"
    assert assessment["automatic_recovery_performed"] is False
    assert assessment["automatic_actions_enabled"] is False
    assert assessment["findings"] == []
    assert kernel.list_events() == events_before
    assert kernel.audit_integrity() == audit_before
    assert kernel.store.list_repair_plans() == plans_before
    assert kernel.store.execution_status_counts() == counts_before


def test_recovery_assessment_prioritizes_database_and_audit_failures(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "recovery-critical.sqlite3")
    monkeypatch.setattr(
        kernel.health,
        "report",
        lambda: {
            "status": "degraded",
            "checks": {
                "sqlite": {"ok": False, "error": "DatabaseError"},
                "audit_chain": {"ok": False, "reason": "hash_mismatch"},
                "module_dependencies": {"ok": True},
                "capability_grants": {"ok": True},
            },
        },
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    assert assessment["status"] == "attention_required"
    assert [item["priority"] for item in assessment["findings"]] == ["P0", "P0"]
    assert all(item["executable"] is False for item in assessment["findings"])
    assert all(item["requires_operator_approval"] for item in assessment["findings"])


def test_recovery_assessment_detects_stale_executions_without_mutating_them(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "recovery-stale.sqlite3")
    stale = [{
        "execution_id": "execution-1",
        "status": "running",
        "recovery_reason": "expired_lease",
        "tenant_id": "tenant-private",
    }]
    monkeypatch.setattr(
        kernel.store, "list_recoverable_executions", lambda *args, **kwargs: stale,
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    finding = next(
        item for item in assessment["findings"]
        if item["check"] == "stale_executions_detected"
    )
    assert finding["priority"] == "P1"
    assert finding["evidence"] == {"count": 1}
    assert finding["executable"] is False
    assert "tenant-private" not in str(assessment)


def test_recovery_assessment_flags_quarantined_repair_plans(tmp_path):
    kernel = Kernel(tmp_path / "recovery-plans.sqlite3")
    plan = kernel.repair_planner.create_plan({
        "status": "attention_required",
        "findings": [{
            "check": "module_dependencies",
            "severity": "high",
            "recommendation": "Review dependencies.",
        }],
    })
    stored = kernel.repair_planner._plans[plan["plan_id"]]
    stored["status"] = "recovery_required"
    kernel.store.save_repair_plan(
        plan["plan_id"], stored, "2026-12-24T12:00:00+00:00",
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    finding = next(
        item for item in assessment["findings"]
        if item["check"] == "repair_plans_require_manual_recovery"
    )
    assert finding["evidence"]["count"] == 1
    assert finding["executable"] is False


@pytest.mark.parametrize("value", [0, -1, 604801, True, 1.5])
def test_recovery_assessment_rejects_invalid_stale_threshold(tmp_path, value):
    kernel = Kernel(tmp_path / "recovery-invalid-threshold.sqlite3")
    with pytest.raises(ValueError, match="stale_after_seconds"):
        kernel.recovery_manager.assess(stale_after_seconds=value)


@pytest.mark.parametrize("value", ["not-a-time", "2026-12-24T12:00:00"])
def test_recovery_assessment_requires_timezone_aware_timestamp(tmp_path, value):
    kernel = Kernel(tmp_path / "recovery-invalid-time.sqlite3")
    with pytest.raises(ValueError, match="timezone-aware"):
        kernel.recovery_manager.assess(as_of=value)



def test_recovery_assessment_does_not_treat_missing_health_checks_as_healthy(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "recovery-missing-health-check.sqlite3")
    monkeypatch.setattr(
        kernel.health, "report",
        lambda: {"status": "healthy", "checks": {"sqlite": {"ok": True}}},
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    missing = [
        item for item in assessment["findings"]
        if item["check"] == "health_check_missing"
    ]
    assert assessment["status"] == "attention_required"
    assert len(missing) == 3
    assert all(item["executable"] is False for item in missing)



def test_recovery_assessment_rejects_health_checks_without_boolean_status(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "recovery-malformed-health-check.sqlite3")
    monkeypatch.setattr(
        kernel.health, "report",
        lambda: {
            "status": "healthy",
            "checks": {
                "sqlite": {"integrity": "ok"},
                "audit_chain": {"ok": True},
                "module_dependencies": {"ok": True},
                "capability_grants": {"ok": True},
            },
        },
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    assert assessment["status"] == "attention_required"
    assert any(
        item["check"] == "health_check_missing"
        and item["evidence"]["missing_check"] == "sqlite"
        for item in assessment["findings"]
    )



def test_recovery_assessment_reports_pending_encrypted_snapshot_cleanup(tmp_path):
    kernel = Kernel(tmp_path / "recovery-pending-snapshot-cleanup.sqlite3")
    plan = kernel.repair_planner.create_plan({
        "status": "attention_required",
        "findings": [{
            "check": "module_dependencies",
            "severity": "high",
            "recommendation": "Review dependency state.",
        }],
    })
    stored = kernel.repair_planner._plans[plan["plan_id"]]
    stored["status"] = "rolled_back"
    stored["execution"] = {
        "rollback": "completed",
        "snapshot_cleanup": "pending",
    }
    kernel.store.save_repair_plan(
        plan["plan_id"], stored, "2026-12-24T12:00:00+00:00",
    )

    assessment = kernel.recovery_manager.assess(as_of="2026-12-24T12:00:00+00:00")

    finding = next(
        item for item in assessment["findings"]
        if item["check"] == "snapshot_cleanup_pending"
    )
    assert finding["priority"] == "P2"
    assert finding["evidence"]["count"] == 1
    assert assessment["pending_snapshot_cleanup_count"] == 1
