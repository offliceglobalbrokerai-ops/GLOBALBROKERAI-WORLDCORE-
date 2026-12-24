"""Regression tests for the Kernel module registry's restore boundary."""

from dataclasses import dataclass

import pytest

from worldcore.kernel import ModuleRegistry, ModuleState


@dataclass
class ExampleModule:
    module_id: str = "registry_example"
    version: str = "1.0.0"


@pytest.mark.parametrize("invalid_state", ["enabled", "registered", None, object()])
def test_registry_restore_rejects_non_enum_state_without_mutation(invalid_state):
    registry = ModuleRegistry()
    original = registry.register(ExampleModule())

    with pytest.raises(ValueError, match="ModuleState"):
        registry.restore("registry_example", invalid_state)

    assert registry.get("registry_example") == original
    assert registry.get("registry_example").state is ModuleState.REGISTERED


def test_registry_restore_accepts_valid_enum_state():
    registry = ModuleRegistry()
    registry.register(ExampleModule())

    restored = registry.restore("registry_example", ModuleState.DISABLED)

    assert restored.state is ModuleState.DISABLED
    assert registry.get("registry_example").state is ModuleState.DISABLED


def test_registry_restore_rejects_unknown_module():
    registry = ModuleRegistry()

    with pytest.raises(KeyError, match="unknown module"):
        registry.restore("missing", ModuleState.REGISTERED)


@pytest.mark.parametrize("target_state", [ModuleState.REGISTERED, ModuleState.DISABLED])
def test_registry_restore_cannot_deactivate_dependency_of_enabled_module(target_state):
    registry = ModuleRegistry()
    registry.register(ExampleModule(module_id="base"))
    registry.register(
        ExampleModule(module_id="extension"),
        dependencies=("base",),
    )
    registry.enable("base")
    registry.enable("extension")

    with pytest.raises(ValueError, match="enabled dependents"):
        registry.restore("base", target_state)

    assert registry.get("base").state is ModuleState.ENABLED
    assert registry.get("extension").state is ModuleState.ENABLED
