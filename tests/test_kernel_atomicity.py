"""Regression tests for atomic lifecycle state and audit commits."""

import sqlite3

import pytest

from worldcore.kernel.atomic import persist_mutation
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


def test_reused_event_id_requires_identical_timestamp(tmp_path):
    kernel = Kernel(tmp_path / "kernel.db")
    operation = ("save_config", "sample", {"enabled": True}, "2026-12-23T05:00:00+00:00")
    payload = {"key": "sample"}
    persist_mutation(
        kernel.store, operation, "stable-event-id", "kernel.config.changed",
        payload, "2026-12-23T05:00:00+00:00", "test-actor",
    )

    assert persist_mutation(
        kernel.store, operation, "stable-event-id", "kernel.config.changed",
        payload, "2026-12-23T05:00:00+00:00", "test-actor",
    ) is False

    changed_operation = (
        "save_config", "sample", {"enabled": False}, "2026-12-23T05:01:00+00:00"
    )
    with pytest.raises(ValueError, match="different audit content"):
        persist_mutation(
            kernel.store, changed_operation, "stable-event-id",
            "kernel.config.changed", payload, "2026-12-23T05:01:00+00:00",
            "test-actor",
        )

    assert kernel.store.get_config("sample") == {
        "key": "sample",
        "value": {"enabled": True},
        "updated_at": "2026-12-23T05:00:00+00:00",
    }
    assert kernel.audit_integrity()["ok"] is True

