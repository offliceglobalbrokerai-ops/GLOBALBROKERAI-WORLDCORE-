"""Atomic audit guarantees for kernel configuration writes."""

import sqlite3

import pytest

from worldcore.kernel import Kernel, KernelConfigManager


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



def test_kernel_store_has_no_unaudited_public_mutation_api(tmp_path):
    kernel = Kernel(tmp_path / "kernel-store-boundary.sqlite3")
    for method in (
        "save_module",
        "save_grant",
        "delete_grant",
        "delete_module",
        "save_config",
        "delete_config",
        "save_plugin_manifest",
        "delete_plugin_manifest",
    ):
        assert not hasattr(kernel.store, method)

    with pytest.raises(TypeError, match="audited mutation callback"):
        KernelConfigManager(kernel.store, None)
