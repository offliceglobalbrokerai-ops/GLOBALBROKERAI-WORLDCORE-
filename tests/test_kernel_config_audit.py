"""Atomic audit guarantees for kernel configuration writes."""

import sqlite3

import pytest

from worldcore.kernel import Kernel


def test_kernel_configuration_writes_are_audited_and_survive_restart(tmp_path):
    database = tmp_path / "kernel-config-audit.sqlite3"
    kernel = Kernel(database)
    kernel.config.set("runtime.mode", {"profile": "local", "safe": True})

    restored = Kernel(database)
    assert restored.config.get("runtime.mode")["value"] == {
        "profile": "local",
        "safe": True,
    }
    events = restored.list_events()
    assert any(
        item["name"] == "kernel.config.updated"
        and item["payload"] == {"key": "runtime.mode"}
        for item in events
    )
    assert restored.audit_integrity()["ok"] is True


def test_kernel_configuration_delete_is_audited_only_when_a_key_exists(tmp_path):
    kernel = Kernel(tmp_path / "kernel-config-delete.sqlite3")
    assert kernel.config.delete("runtime.mode") is False
    assert not any(item["name"] == "kernel.config.deleted" for item in kernel.list_events())

    kernel.config.set("runtime.mode", "local")
    assert kernel.config.delete("runtime.mode") is True
    assert kernel.config.get("runtime.mode") is None
    assert any(item["name"] == "kernel.config.deleted" for item in kernel.list_events())
    assert kernel.audit_integrity()["ok"] is True


def test_kernel_configuration_and_audit_roll_back_together(tmp_path):
    kernel = Kernel(tmp_path / "kernel-config-rollback.sqlite3")
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_config_audit BEFORE INSERT ON kernel_audit_log
               WHEN NEW.action = 'kernel.config.updated'
               BEGIN SELECT RAISE(ABORT, 'injected config audit failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected config audit failure"):
        kernel.config.set("runtime.mode", "local")

    assert kernel.config.get("runtime.mode") is None
    assert not any(item["name"] == "kernel.config.updated" for item in kernel.list_events())
    assert kernel.audit_integrity()["ok"] is True



def test_kernel_configuration_audit_preserves_explicit_actor(tmp_path):
    kernel = Kernel(tmp_path / "kernel-config-actor.sqlite3")
    kernel.config.set("runtime.mode", "local", actor_id="operator-42")
    kernel.config.delete("runtime.mode", actor_id="operator-42")

    entries = [
        item for item in kernel.list_audit()
        if item["action"] in {"kernel.config.updated", "kernel.config.deleted"}
    ]
    assert [item["actor_id"] for item in entries] == ["operator-42", "operator-42"]
    assert kernel.audit_integrity()["ok"] is True
