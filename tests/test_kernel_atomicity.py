"""Regression tests for atomic lifecycle state and audit commits."""

import sqlite3

import pytest

from worldcore.kernel.events import Event
from worldcore.kernel.runtime import Kernel


def _fail_audit_insert(kernel: Kernel) -> None:
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_kernel_audit BEFORE INSERT ON kernel_audit_log
               BEGIN SELECT RAISE(ABORT, 'injected audit failure'); END"""
        )


def test_module_registration_rolls_back_when_audit_insert_fails(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    _fail_audit_insert(kernel)

    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        kernel.register_module("atomic_module", "1.0.0")

    assert kernel.registry.get("atomic_module") is None
    assert kernel.store.list_modules() == []
    assert kernel.store.list_events() == []
    assert kernel.store.list_audit() == []


def test_module_state_change_rolls_back_when_audit_insert_fails(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    kernel.register_module("atomic_module", "1.0.0")
    previous_event_count = len(kernel.store.list_events())
    _fail_audit_insert(kernel)

    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        kernel.enable_module("atomic_module")

    assert kernel.registry.get("atomic_module").state.value == "registered"
    assert kernel.store.list_modules()[0]["state"] == "registered"
    assert len(kernel.store.list_events()) == previous_event_count


def test_grant_rolls_back_when_audit_insert_fails(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    kernel.register_module("atomic_module", "1.0.0")
    previous_event_count = len(kernel.store.list_events())
    _fail_audit_insert(kernel)

    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        kernel.grant_capability("atomic_module", "files.read")

    assert not kernel.policy.is_allowed("atomic_module", "files.read")
    assert kernel.store.list_grants() == []
    assert len(kernel.store.list_events()) == previous_event_count


def test_unregister_rolls_back_module_and_grants_when_audit_insert_fails(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    kernel.register_module("atomic_module", "1.0.0")
    kernel.grant_capability("atomic_module", "files.read")
    published = []
    kernel.events.subscribe("kernel.module.unregistered", published.append)
    previous_event_count = len(kernel.store.list_events())
    _fail_audit_insert(kernel)

    with pytest.raises(sqlite3.IntegrityError, match="injected audit failure"):
        kernel.unregister_module("atomic_module")

    assert kernel.registry.get("atomic_module") is not None
    assert kernel.policy.is_allowed("atomic_module", "files.read")
    assert len(kernel.store.list_modules()) == 1
    assert kernel.store.list_grants() == [("atomic_module", "files.read")]
    assert len(kernel.store.list_events()) == previous_event_count
    assert published == []



def test_public_lifecycle_commit_cannot_inject_unregistered_enabled_module(tmp_path):
    kernel = Kernel(tmp_path / "kernel-commit-boundary.sqlite3")
    event = Event("kernel.module.enabled", {"module_id": "injected_module"})

    with pytest.raises(ValueError, match="in-memory registry"):
        kernel.commit_lifecycle_mutation(
            event,
            ("save_module", "injected_module", "1.0.0", "enabled", ()),
            actor_id="test",
        )

    assert kernel.store.list_modules() == []
    assert kernel.list_events() == []
    assert kernel.audit_integrity()["ok"] is True


def test_public_lifecycle_commit_rejects_mismatched_event_payload(tmp_path):
    kernel = Kernel(tmp_path / "kernel-commit-payload.sqlite3")
    kernel.register_module("different_module", "1.0")
    kernel.enable_module("different_module")
    event = Event("kernel.module.enabled", {"module_id": "declared_module"})

    with pytest.raises(ValueError, match="do not match the audit event payload"):
        kernel.commit_lifecycle_mutation(
            event,
            ("save_module", "different_module", "1.0", "enabled", ()),
            actor_id="test",
        )

    assert kernel.store.list_modules()[0]["state"] == "enabled"
    assert any(item["name"] == "kernel.module.enabled" for item in kernel.list_events())



def test_public_lifecycle_commit_cannot_grant_without_policy_transition(tmp_path):
    kernel = Kernel(tmp_path / "kernel-commit-grant.sqlite3")
    kernel.register_module("grant_module", "1.0")
    event = Event(
        "kernel.capability.granted",
        {"module_id": "grant_module", "capability": "files.read"},
    )

    with pytest.raises(ValueError, match="in-memory policy"):
        kernel.commit_lifecycle_mutation(
            event, ("save_grant", "grant_module", "files.read"), actor_id="test"
        )

    assert not kernel.policy.is_allowed("grant_module", "files.read")
    assert kernel.store.list_grants() == []


def test_public_lifecycle_commit_cannot_remove_registered_module_outside_registry(tmp_path):
    kernel = Kernel(tmp_path / "kernel-commit-remove.sqlite3")
    kernel.register_module("retained_module", "1.0")
    event = Event("kernel.module.unregistered", {"module_id": "retained_module"})

    with pytest.raises(ValueError, match="in-memory registry"):
        kernel.commit_lifecycle_mutation(
            event, ("delete_module", "retained_module"), actor_id="test"
        )

    assert kernel.registry.get("retained_module") is not None
    assert len(kernel.store.list_modules()) == 1
