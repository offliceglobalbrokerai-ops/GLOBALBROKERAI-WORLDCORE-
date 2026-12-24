"""Transactional consistency tests for Kernel Core module lifecycle changes."""

from dataclasses import dataclass

import pytest

from worldcore.kernel import Kernel, ModuleState


@dataclass(frozen=True)
class Module:
    module_id: str = "core_consistency"
    version: str = "1.0.0"


def _kernel(tmp_path):
    return Kernel(tmp_path / "kernel-consistency.sqlite3")


def _fail(*args, **kwargs):
    raise OSError("simulated persistence failure")


def test_register_rolls_back_registry_when_database_write_fails(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    monkeypatch.setattr(kernel.store, "save_module_with_event", _fail)

    with pytest.raises(OSError, match="simulated persistence failure"):
        kernel.register_module(Module.module_id, Module.version)

    assert kernel.registry.get(Module.module_id) is None
    assert kernel.store.list_modules() == []


def test_enable_rolls_back_registry_when_database_write_fails(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    kernel.register_module(Module.module_id, Module.version)
    monkeypatch.setattr(kernel.store, "save_module_with_event", _fail)

    with pytest.raises(OSError, match="simulated persistence failure"):
        kernel.enable_module(Module.module_id)

    assert kernel.registry.get(Module.module_id).state is ModuleState.REGISTERED
    assert kernel.store.list_modules()[0]["state"] == ModuleState.REGISTERED.value


def test_disable_rolls_back_registry_when_database_write_fails(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    kernel.register_module(Module.module_id, Module.version)
    kernel.enable_module(Module.module_id)
    monkeypatch.setattr(kernel.store, "save_module_with_event", _fail)

    with pytest.raises(OSError, match="simulated persistence failure"):
        kernel.disable_module(Module.module_id)

    assert kernel.registry.get(Module.module_id).state is ModuleState.ENABLED
    assert kernel.store.list_modules()[0]["state"] == ModuleState.ENABLED.value


def test_unregister_restores_module_and_grants_when_database_delete_fails(
    tmp_path, monkeypatch
):
    kernel = _kernel(tmp_path)
    kernel.register_module(Module.module_id, Module.version)
    kernel.grant_capability(Module.module_id, "data.read")
    monkeypatch.setattr(kernel.store, "delete_module_with_event", _fail)

    with pytest.raises(OSError, match="simulated persistence failure"):
        kernel.unregister_module(Module.module_id)

    restored = kernel.registry.get(Module.module_id)
    assert restored is not None
    assert restored.state is ModuleState.REGISTERED
    assert kernel.policy.is_allowed(Module.module_id, "data.read")
    assert kernel.store.list_modules()[0]["module_id"] == Module.module_id
    assert kernel.store.list_grants() == [(Module.module_id, "data.read")]
