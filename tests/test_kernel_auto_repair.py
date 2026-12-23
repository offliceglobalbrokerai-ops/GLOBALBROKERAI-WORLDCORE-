"""Tests for conservative kernel automatic repair."""
from worldcore.kernel.runtime import Kernel


def test_auto_repair_removes_only_orphaned_persisted_capability_grants(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    kernel.store.save_grant("missing.module", "plugin.execute")
    kernel.store.save_grant("missing.module", "data.read")

    plan = kernel.auto_repair.plan()
    assert plan["health"]["checks"]["capability_grants"]["orphaned_modules"] == ["missing.module"]
    assert plan["status"] == "repairable"
    assert plan["candidates"] == [
        {"action": "remove_orphaned_capability_grants", "module_id": "missing.module"}
    ]
    assert kernel.store.list_grants() == [
        ("missing.module", "data.read"),
        ("missing.module", "plugin.execute"),
    ]

    result = kernel.auto_repair.repair()

    assert result["status"] == "repaired"
    assert result["repaired"] == [
        {"module_id": "missing.module", "capability": "data.read"},
        {"module_id": "missing.module", "capability": "plugin.execute"},
    ]
    assert kernel.store.list_grants() == []
    assert kernel.audit_integrity()["ok"] is True
    audit = kernel.list_audit()
    assert sum(
        item["action"] == "kernel.auto_repair.orphaned_capability_grant_removed"
        for item in audit
    ) == 2


def test_auto_repair_is_idempotent_when_no_safe_finding_exists(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")

    first = kernel.auto_repair.repair()
    second = kernel.auto_repair.repair()

    assert first["repaired"] == []
    assert second["repaired"] == []
    assert second["status"] == "no_safe_repairs"

def test_auto_repair_preserves_grants_for_registered_modules(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    kernel.register_module("valid.module", "1.0.0")
    kernel.store.save_grant("valid.module", "plugin.execute")

    result = kernel.auto_repair.repair()

    assert result["repaired"] == []
    assert kernel.store.list_grants() == [("valid.module", "plugin.execute")]
