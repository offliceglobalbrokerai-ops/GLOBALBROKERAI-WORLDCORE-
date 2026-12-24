"""Approval, risk-gating and rollback tests for Kernel Repair Planner."""
import json
import sqlite3

import pytest

from worldcore.kernel import Kernel, RepairHandler


def _diagnostic(check="module_dependencies"):
    return {
        "status": "attention_required",
        "findings": [{
            "check": check,
            "severity": "high",
            "recommendation": "Review and reconcile the reported dependency.",
        }],
    }


def _handler(*, verified=True, fail_apply=False):
    calls = []
    def backup(context):
        calls.append(("backup", context["plan_id"]))
        return {"before": "known-good"}
    def apply(context):
        calls.append(("apply", context["operation"]))
        if fail_apply:
            raise OSError("private path")
        return {"changed": True}
    def verify(context):
        calls.append(("verify", context["finding"]))
        return verified
    def rollback(snapshot, context):
        calls.append(("rollback", snapshot["before"]))
    return RepairHandler(backup, apply, verify, rollback), calls


def _approved_plan(kernel):
    plan = kernel.repair_planner.create_plan(_diagnostic())
    approved = kernel.repair_planner.approve(
        plan["plan_id"], approver_id="operator-1", plan_digest=plan["plan_digest"]
    )
    return plan, approved


def test_repair_plan_is_read_only_and_marks_missing_adapter_non_executable(tmp_path):
    kernel = Kernel(tmp_path / "repair-plan.sqlite3")
    before_modules = kernel.list_modules()

    plan = kernel.repair_planner.create_plan(_diagnostic())

    assert plan["status"] == "pending_approval"
    assert plan["proposals"][0]["risk"] == "high"
    assert plan["proposals"][0]["requires_approval"] is True
    assert plan["proposals"][0]["executable"] is False
    assert kernel.list_modules() == before_modules
    assert kernel.list_events()[0]["name"] == "kernel.repair.plan_created"
    assert kernel.audit_integrity()["ok"] is True


def test_in_memory_plan_tampering_is_quarantined_before_approval(tmp_path):
    kernel = Kernel(tmp_path / "repair-memory-tamper-approval.sqlite3")
    plan = kernel.repair_planner.create_plan(_diagnostic())
    internal = kernel.repair_planner._plans[plan["plan_id"]]
    internal["proposals"][0]["recommendation"] = "tampered after creation"

    with pytest.raises(ValueError, match="integrity check failed"):
        kernel.repair_planner.approve(
            plan["plan_id"],
            approver_id="operator-1",
            plan_digest=plan["plan_digest"],
        )

    restored = kernel.repair_planner.get_plan(plan["plan_id"])
    assert restored["status"] == "integrity_error"
    assert restored["approval"] is None
    assert "All approval, execution and rollback actions are blocked." in (
        restored["execution"]["recovery_note"]
    )


def test_in_memory_plan_tampering_blocks_execution_before_handler_runs(tmp_path):
    kernel = Kernel(tmp_path / "repair-memory-tamper-execute.sqlite3")
    handler, calls = _handler()
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan, _ = _approved_plan(kernel)
    internal = kernel.repair_planner._plans[plan["plan_id"]]
    internal["proposals"][0]["recommendation"] = "tampered after approval"

    with pytest.raises(ValueError, match="integrity check failed"):
        kernel.repair_planner.execute(
            plan["plan_id"], approver_id="operator-1"
        )

    assert calls == []
    assert kernel.repair_planner.get_plan(plan["plan_id"])["status"] == "integrity_error"


def test_repair_plan_rejects_tampered_digest_and_wrong_actor(tmp_path):
    kernel = Kernel(tmp_path / "repair-approval.sqlite3")
    plan, _ = _approved_plan(kernel)
    with pytest.raises(ValueError, match="only a pending"):
        kernel.repair_planner.approve(
            plan["plan_id"], approver_id="operator-2", plan_digest=plan["plan_digest"]
        )
    plan2 = kernel.repair_planner.create_plan(_diagnostic())
    with pytest.raises(ValueError, match="digest mismatch"):
        kernel.repair_planner.approve(
            plan2["plan_id"], approver_id="operator-1", plan_digest="0" * 64
        )


def test_repair_execution_requires_registered_handler_and_matching_approver(tmp_path):
    kernel = Kernel(tmp_path / "repair-execution-gate.sqlite3")
    plan, _ = _approved_plan(kernel)
    with pytest.raises(PermissionError, match="does not match"):
        kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-2")
    with pytest.raises(ValueError, match="repair handler"):
        kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")


def test_repair_execution_backs_up_verifies_and_supports_explicit_rollback(tmp_path):
    kernel = Kernel(tmp_path / "repair-rollback.sqlite3")
    handler, calls = _handler()
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan = kernel.repair_planner.create_plan(_diagnostic())
    assert plan["proposals"][0]["executable"] is True
    kernel.repair_planner.approve(
        plan["plan_id"], approver_id="operator-1", plan_digest=plan["plan_digest"]
    )

    applied = kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")
    assert applied["status"] == "applied"
    assert applied["execution"]["verified"] is True
    assert calls[:3] == [
        ("backup", plan["plan_id"]),
        ("apply", "module_dependency_reconciliation"),
        ("verify", "module_dependencies"),
    ]

    rolled_back = kernel.repair_planner.rollback(
        plan["plan_id"], approver_id="operator-1"
    )
    assert rolled_back["status"] == "rolled_back"
    assert calls[-1] == ("rollback", "known-good")


def test_failed_post_repair_verification_triggers_rollback(tmp_path):
    kernel = Kernel(tmp_path / "repair-verification-failure.sqlite3")
    handler, calls = _handler(verified=False)
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan, _ = _approved_plan(kernel)

    result = kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")

    assert result["status"] == "rolled_back"
    assert result["execution"]["rollback"] == "completed"
    assert calls[-1] == ("rollback", "known-good")


def test_apply_exception_is_redacted_and_compensated(tmp_path):
    kernel = Kernel(tmp_path / "repair-apply-failure.sqlite3")
    handler, calls = _handler(fail_apply=True)
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan, _ = _approved_plan(kernel)

    result = kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")

    assert result["status"] == "rolled_back"
    assert result["execution"]["error_type"] == "OSError"
    assert "private path" not in str(result)
    assert calls[-1] == ("rollback", "known-good")


def test_unknown_repair_operation_cannot_be_registered(tmp_path):
    kernel = Kernel(tmp_path / "repair-allowlist.sqlite3")
    handler, _ = _handler()
    with pytest.raises(ValueError, match="allowlist"):
        kernel.repair_planner.register_handler("run_shell", handler)


def test_repair_plan_preserves_self_doctor_priority_order_and_explanations(tmp_path):
    kernel = Kernel(tmp_path / "repair-priority.sqlite3")
    diagnostic = {
        "status": "attention_required",
        "findings": [
            {
                "check": "module_dependencies",
                "severity": "high",
                "recommendation": "Review dependencies.",
            },
            {
                "check": "sqlite",
                "severity": "critical",
                "recommendation": "Preserve the database and investigate.",
            },
            {
                "check": "audit_chain",
                "severity": "critical",
                "recommendation": "Preserve audit evidence.",
            },
        ],
    }

    plan = kernel.repair_planner.create_plan(diagnostic)

    assert [item["finding"] for item in plan["proposals"]] == [
        "audit_chain",
        "sqlite",
        "module_dependencies",
    ]
    assert [item["priority"] for item in plan["proposals"]] == ["P0", "P0", "P1"]
    assert [item["priority_score"] for item in plan["proposals"]] == [100, 100, 80]
    assert [item["priority_rank"] for item in plan["proposals"]] == [1, 2, 3]
    assert all(item["priority_reason"] for item in plan["proposals"])
    assert all(item["requires_approval"] for item in plan["proposals"])
    assert all(not item["executable"] for item in plan["proposals"])


def test_repair_plan_conservatively_prioritizes_unknown_finding_severity(tmp_path):
    kernel = Kernel(tmp_path / "repair-unknown-priority.sqlite3")
    diagnostic = {
        "status": "attention_required",
        "findings": [{
            "check": "sqlite",
            "severity": "unclassified",
            "recommendation": "Review database state.",
        }],
    }

    plan = kernel.repair_planner.create_plan(diagnostic)

    proposal = plan["proposals"][0]
    assert proposal["priority"] == "P0"
    assert proposal["priority_score"] == 100
    assert proposal["priority_floor_applied"] is True
    assert proposal["reported_severity"] == "unclassified"
    assert "Minimum severity floor" in proposal["priority_reason"]
    assert proposal["risk"] == "critical"


def test_repair_plan_cannot_downgrade_known_critical_finding(tmp_path):
    kernel = Kernel(tmp_path / "repair-severity-floor.sqlite3")
    diagnostic = {
        "status": "attention_required",
        "findings": [{
            "check": "audit_chain",
            "severity": "low",
            "recommendation": "Review audit evidence.",
        }],
    }

    plan = kernel.repair_planner.create_plan(diagnostic)

    proposal = plan["proposals"][0]
    assert proposal["severity"] == "critical"
    assert proposal["priority"] == "P0"
    assert proposal["priority_floor_applied"] is True
    assert proposal["reported_severity"] == "low"


def test_repair_plan_keeps_optional_sandbox_advisory_informational(tmp_path):
    kernel = Kernel(tmp_path / "repair-sandbox-advisory.sqlite3")
    diagnostic = {
        "status": "advisory",
        "findings": [{
            "check": "execution",
            "severity": "info",
            "recommendation": "Review sandbox readiness before enabling execution.",
        }],
    }

    plan = kernel.repair_planner.create_plan(diagnostic)

    proposal = plan["proposals"][0]
    assert proposal["priority"] == "P4"
    assert proposal["severity"] == "info"
    assert proposal["priority_floor_applied"] is False
    assert proposal["risk"] == "medium"


def test_repair_plan_and_approval_survive_kernel_restart(tmp_path):
    database = tmp_path / "repair-plan-persistence.sqlite3"
    first_kernel = Kernel(database)
    handler, _ = _handler()
    first_kernel.repair_planner.register_handler(
        "module_dependency_reconciliation", handler
    )
    plan = first_kernel.repair_planner.create_plan(_diagnostic())
    assert plan["proposals"][0]["executable"] is True
    approved = first_kernel.repair_planner.approve(
        plan["plan_id"],
        approver_id="operator-1",
        plan_digest=plan["plan_digest"],
    )

    restarted_kernel = Kernel(database)
    restored = restarted_kernel.repair_planner.get_plan(plan["plan_id"])

    assert restored["plan_id"] == approved["plan_id"]
    assert restored["status"] == "approved"
    assert restored["approval"]["approver_id"] == "operator-1"
    assert restored["plan_digest"] == plan["plan_digest"]
    assert restored["proposals"][0]["executable"] is False
    assert "create and review a new plan" in restored["proposals"][0]["execution_note"]
    with pytest.raises(ValueError, match="exactly one proposal"):
        restarted_kernel.repair_planner.execute(
            plan["plan_id"], approver_id="operator-1"
        )


def test_applied_plan_after_restart_requires_manual_recovery(tmp_path):
    database = tmp_path / "repair-recovery-required.sqlite3"
    first_kernel = Kernel(database)
    handler, _ = _handler()
    first_kernel.repair_planner.register_handler(
        "module_dependency_reconciliation", handler
    )
    plan, _ = _approved_plan(first_kernel)
    applied = first_kernel.repair_planner.execute(
        plan["plan_id"], approver_id="operator-1"
    )
    assert applied["status"] == "applied"

    restarted_kernel = Kernel(database)
    restored = restarted_kernel.repair_planner.get_plan(plan["plan_id"])

    assert restored["status"] == "recovery_required"
    assert restored["execution"]["rollback"] == "snapshot_not_persisted"
    with pytest.raises(ValueError, match="only an applied plan"):
        restarted_kernel.repair_planner.rollback(
            plan["plan_id"], approver_id="operator-1"
        )


def test_tampered_persisted_plan_is_quarantined_after_restart(tmp_path):
    database = tmp_path / "repair-plan-tamper.sqlite3"
    kernel = Kernel(database)
    plan = kernel.repair_planner.create_plan(_diagnostic())

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT plan_payload FROM kernel_repair_plans WHERE plan_id = ?",
            (plan["plan_id"],),
        ).fetchone()
        payload = json.loads(row[0])
        payload["proposals"][0]["recommendation"] = "tampered recommendation"
        connection.execute(
            "UPDATE kernel_repair_plans SET plan_payload = ? WHERE plan_id = ?",
            (json.dumps(payload), plan["plan_id"]),
        )

    restarted_kernel = Kernel(database)
    restored = restarted_kernel.repair_planner.get_plan(plan["plan_id"])

    assert restored["status"] == "integrity_error"
    assert "All plan actions are blocked." in restored["execution"]["recovery_note"]
    with pytest.raises(ValueError, match="only a pending plan"):
        restarted_kernel.repair_planner.approve(
            plan["plan_id"],
            approver_id="operator-1",
            plan_digest=plan["plan_digest"],
        )




class _TestSnapshotCodec:
    """Non-cryptographic test double; production codecs must use authenticated encryption."""

    def seal(self, snapshot, context):
        return b"TEST-CIPHERTEXT:" + str(snapshot).encode("utf-8")

    def open(self, ciphertext, context):
        prefix = b"TEST-CIPHERTEXT:"
        if not ciphertext.startswith(prefix):
            raise ValueError("invalid test snapshot envelope")
        return ciphertext[len(prefix):].decode("utf-8")


def test_encrypted_snapshot_is_restored_for_rollback_after_restart(tmp_path):
    database = tmp_path / "repair-encrypted-snapshot.sqlite3"
    codec = _TestSnapshotCodec()
    first_kernel = Kernel(database, repair_snapshot_codec=codec)
    handler, calls = _handler()
    first_kernel.repair_planner.register_handler(
        "module_dependency_reconciliation", handler
    )
    plan, _ = _approved_plan(first_kernel)
    applied = first_kernel.repair_planner.execute(
        plan["plan_id"], approver_id="operator-1"
    )
    assert applied["status"] == "applied"
    assert applied["execution"]["snapshot"]["storage"] == "encrypted_sqlite"

    stored = first_kernel.store.get_repair_snapshot(plan["plan_id"])
    assert stored is not None
    assert stored["ciphertext"].startswith(b"TEST-CIPHERTEXT:")
    assert b"known-good" not in stored["ciphertext"]

    restarted_kernel = Kernel(database, repair_snapshot_codec=codec)
    restored = restarted_kernel.repair_planner.get_plan(plan["plan_id"])
    assert restored["status"] == "applied"
    restarted_kernel.repair_planner.register_handler(
        "module_dependency_reconciliation", handler
    )
    rolled_back = restarted_kernel.repair_planner.rollback(
        plan["plan_id"], approver_id="operator-1"
    )
    assert rolled_back["status"] == "rolled_back"
    assert restarted_kernel.store.get_repair_snapshot(plan["plan_id"]) is None
    assert calls[-1] == ("rollback", "known-good")


def test_encrypted_snapshot_integrity_failure_requires_manual_recovery(tmp_path):
    database = tmp_path / "repair-encrypted-snapshot-tamper.sqlite3"
    codec = _TestSnapshotCodec()
    kernel = Kernel(database, repair_snapshot_codec=codec)
    handler, _ = _handler()
    kernel.repair_planner.register_handler(
        "module_dependency_reconciliation", handler
    )
    plan, _ = _approved_plan(kernel)
    kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")

    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE kernel_repair_snapshots SET ciphertext = ? WHERE plan_id = ?",
            (sqlite3.Binary(b"tampered"), plan["plan_id"]),
        )

    restarted = Kernel(database, repair_snapshot_codec=codec)
    restored = restarted.repair_planner.get_plan(plan["plan_id"])
    assert restored["status"] == "recovery_required"
    assert restored["execution"]["rollback"] == "snapshot_unavailable"
    with pytest.raises(ValueError, match="only an applied plan"):
        restarted.repair_planner.rollback(
            plan["plan_id"], approver_id="operator-1"
        )



def test_repair_snapshot_store_rejects_payloads_over_16_mib(tmp_path):
    kernel = Kernel(tmp_path / "repair-snapshot-size-limit.sqlite3")
    plan = kernel.repair_planner.create_plan(_diagnostic())

    with pytest.raises(ValueError, match="16 MiB"):
        kernel.store.save_repair_snapshot(
            plan["plan_id"], b"x" * (16 * 1024 * 1024 + 1), "2026-12-24T00:00:00+00:00"
        )

    assert kernel.store.get_repair_snapshot(plan["plan_id"]) is None


def test_snapshot_cleanup_failure_does_not_change_successful_rollback_state(tmp_path):
    kernel = Kernel(tmp_path / "repair-snapshot-cleanup-failure.sqlite3",
                    repair_snapshot_codec=_TestSnapshotCodec())
    handler, _ = _handler()
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan, _ = _approved_plan(kernel)
    applied = kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")
    assert applied["status"] == "applied"

    def fail_delete(_plan_id):
        raise OSError("disk temporarily unavailable")

    kernel.store.delete_repair_snapshot = fail_delete
    rolled_back = kernel.repair_planner.rollback(
        plan["plan_id"], approver_id="operator-1"
    )

    assert rolled_back["status"] == "rolled_back"
    assert rolled_back["execution"]["rollback"] == "completed"
    assert rolled_back["execution"]["snapshot_cleanup"] == "pending"


class _NoneSnapshotCodec:
    """Test codec that preserves a legitimate None snapshot value."""

    def seal(self, snapshot, context):
        assert snapshot is None
        return b"TEST-NONE-SNAPSHOT"

    def open(self, ciphertext, context):
        if ciphertext != b"TEST-NONE-SNAPSHOT":
            raise ValueError("invalid None snapshot envelope")
        return None


def test_none_is_a_valid_encrypted_recovery_snapshot(tmp_path):
    database = tmp_path / "repair-none-snapshot.sqlite3"
    codec = _NoneSnapshotCodec()
    kernel = Kernel(database, repair_snapshot_codec=codec)
    calls = []

    handler = RepairHandler(
        backup=lambda _context: None,
        apply=lambda _context: {"changed": True},
        verify=lambda _context: True,
        rollback=lambda snapshot, _context: calls.append(snapshot),
    )
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan, _ = _approved_plan(kernel)
    applied = kernel.repair_planner.execute(plan["plan_id"], approver_id="operator-1")
    assert applied["status"] == "applied"

    restarted = Kernel(database, repair_snapshot_codec=codec)
    restarted.repair_planner.register_handler("module_dependency_reconciliation", handler)
    restored = restarted.repair_planner.get_plan(plan["plan_id"])
    assert restored["status"] == "applied"
    rolled_back = restarted.repair_planner.rollback(
        plan["plan_id"], approver_id="operator-1"
    )

    assert rolled_back["status"] == "rolled_back"
    assert calls == [None]
