from dataclasses import dataclass

import pytest

from worldcore.kernel.capabilities import CapabilityPolicy
from worldcore.kernel.events import Event, EventBus
from worldcore.kernel.registry import ModuleRegistry, ModuleState


@dataclass
class ExampleModule:
    module_id: str = "example"
    version: str = "1.0.0"


def test_registry_lifecycle_and_sorted_listing() -> None:
    registry = ModuleRegistry()
    registered = registry.register(ExampleModule())
    assert registered.state is ModuleState.REGISTERED
    assert registry.enable("example").state is ModuleState.ENABLED
    assert registry.disable("example").state is ModuleState.DISABLED
    assert [item.module_id for item in registry.list_modules()] == ["example"]


def test_registry_rejects_duplicate_and_unknown_modules() -> None:
    registry = ModuleRegistry()
    registry.register(ExampleModule())
    with pytest.raises(ValueError):
        registry.register(ExampleModule())
    with pytest.raises(KeyError):
        registry.enable("missing")


def test_capabilities_are_denied_until_granted() -> None:
    policy = CapabilityPolicy()
    assert not policy.is_allowed("plugin-a", "network")
    policy.grant("plugin-a", "network")
    assert policy.is_allowed("plugin-a", "network")
    assert policy.revoke("plugin-a", "network")
    assert not policy.is_allowed("plugin-a", "network")


def test_event_bus_dispatches_to_subscribers() -> None:
    bus = EventBus()
    received: list[Event] = []
    bus.subscribe("kernel.started", received.append)
    event = Event(name="kernel.started", payload={"mode": "local"})
    assert bus.publish(event) == 1
    assert received == [event]


def test_event_bus_without_subscribers_returns_zero() -> None:
    assert EventBus().publish(Event(name="unhandled")) == 0
