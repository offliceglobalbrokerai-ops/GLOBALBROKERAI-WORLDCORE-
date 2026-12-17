"""Transactional lifecycle regression tests."""

import pytest

from worldcore.kernel import Kernel, ModuleState


def test_lifecycle_transition_commits_state_event_and_audit_together(tmp_path):
    database = tmp_path / "transactional-lifecycle.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("transactional", "1.0.0")

    enabled = kernel.enable_module("transactional")

    assert enabled.state is ModuleState.ENABLED
    restored = Kernel(database)
    assert restored.registry.get("transactional").state is ModuleState.ENABLED
    event = next(
        item for item in restored.list_events()
        if item["name"] == "kernel.module.enabled"
    )
    audit = next(
        item for item in restored.list_audit(50)
        if item["action"] == "kernel.module.enabled"
    )
    assert event["event_id"] == audit["event_id"]
    assert restored.audit_integrity()["ok"] is True


def test_failed_persistence_rolls_back_in_memory_lifecycle_state(tmp_path, monkeypatch):
    database = tmp_path / "transactional-rollback.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("rollback", "1.0.0")
    events_before = kernel.list_events()
    audit_before = kernel.list_audit(50)

    def fail_transition(*args, **kwargs):
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(kernel.store, "save_module_transition", fail_transition)

    with pytest.raises(RuntimeError, match="simulated storage failure"):
        kernel.enable_module("rollback")

    assert kernel.registry.get("rollback").state is ModuleState.REGISTERED
    assert kernel.list_events() == events_before
    assert kernel.list_audit(50) == audit_before


def test_failed_disable_persistence_restores_enabled_state(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "transactional-disable-rollback.sqlite3")
    kernel.register_module("rollback-disable", "1.0.0")
    kernel.enable_module("rollback-disable")

    def fail_transition(*args, **kwargs):
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(kernel.store, "save_module_transition", fail_transition)

    with pytest.raises(RuntimeError, match="simulated storage failure"):
        kernel.disable_module("rollback-disable")

    assert kernel.registry.get("rollback-disable").state is ModuleState.ENABLED
