"""Kernel runtime, persistence, lifecycle and security regression tests."""

import sqlite3
from dataclasses import dataclass

import pytest

from worldcore.kernel import Event, EventBus, Kernel, KernelStore, ModuleRegistry, ModuleState
from worldcore.kernel.capabilities import CapabilityPolicy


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


def test_registry_enforces_dependency_order_and_protects_active_dependencies() -> None:
    registry = ModuleRegistry()
    registry.register(ExampleModule("base"))
    registry.register(ExampleModule("extension"), dependencies=("base",))
    with pytest.raises(ValueError, match="enabled first"):
        registry.enable("extension")
    registry.enable("base")
    registry.enable("extension")
    with pytest.raises(ValueError, match="dependents"):
        registry.disable("base")
    registry.disable("extension")
    registry.disable("base")


def test_registry_validates_identifiers_and_dependency_contract() -> None:
    registry = ModuleRegistry()
    with pytest.raises(ValueError):
        registry.register(ExampleModule("../unsafe"))
    with pytest.raises(ValueError):
        registry.register(ExampleModule("self"), dependencies=("self",))
    with pytest.raises(ValueError, match="unknown module dependencies"):
        registry.register(ExampleModule("child"), dependencies=("missing",))


def test_capabilities_are_denied_until_granted_and_idempotent() -> None:
    policy = CapabilityPolicy()
    assert not policy.is_allowed("plugin-a", "network")
    assert policy.grant("plugin-a", "network")
    assert not policy.grant("plugin-a", "network")
    assert policy.is_allowed("plugin-a", "network")
    assert policy.revoke("plugin-a", "network")
    assert not policy.is_allowed("plugin-a", "network")


def test_capability_policy_can_list_and_revoke_all() -> None:
    policy = CapabilityPolicy()
    policy.grant("module-a", "storage.read")
    policy.grant("module-a", "storage.write")
    assert policy.list_grants("module-a") == {
        "module-a": ["storage.read", "storage.write"]
    }
    assert policy.revoke_all("module-a") == ("storage.read", "storage.write")
    assert not policy.list_grants()


def test_event_bus_dispatches_and_unsubscribes() -> None:
    bus = EventBus()
    received: list[Event] = []
    unsubscribe = bus.subscribe("kernel.started", received.append)
    event = Event(name="kernel.started", payload={"mode": "local"})
    assert bus.publish(event) == 1
    assert received == [event]
    assert unsubscribe()
    assert not unsubscribe()
    assert bus.publish(event) == 0


def test_event_bus_without_subscribers_returns_zero() -> None:
    assert EventBus().publish(Event(name="unhandled")) == 0


def test_event_bus_propagates_handler_errors_without_deadlocking() -> None:
    bus = EventBus()

    def fail(_event: Event) -> None:
        raise RuntimeError("handler failed")

    bus.subscribe("failure", fail)
    with pytest.raises(RuntimeError, match="handler failed"):
        bus.publish(Event(name="failure"))
    assert bus.subscriber_count("failure") == 1


def test_kernel_persists_module_states_and_capability_grants(tmp_path) -> None:
    database = tmp_path / "kernel.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("core", "1.0.0")
    kernel.register_module("extension", "1.0.0", ("core",))
    kernel.enable_module("core")
    kernel.enable_module("extension")
    kernel.grant_capability("extension", "storage.read")

    restored = Kernel(database)
    modules = {item.module_id: item for item in restored.list_modules()}
    assert modules["core"].state is ModuleState.ENABLED
    assert modules["extension"].state is ModuleState.ENABLED
    assert modules["extension"].dependencies == ("core",)
    assert restored.policy.is_allowed("extension", "storage.read")


def test_kernel_requires_registered_module_for_capability_grant(tmp_path) -> None:
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    with pytest.raises(KeyError):
        kernel.grant_capability("unknown", "network")


def test_kernel_emits_lifecycle_events(tmp_path) -> None:
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    received: list[Event] = []
    kernel.events.subscribe("kernel.module.registered", received.append)
    kernel.register_module("evented", "1.0.0")
    assert len(received) == 1
    assert received[0].payload["module_id"] == "evented"


def test_kernel_event_journal_survives_restart(tmp_path) -> None:
    database = tmp_path / "events.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("audited", "1.0.0")
    kernel.grant_capability("audited", "storage.read")

    events = Kernel(database).list_events()
    names = [item["name"] for item in events]
    assert "kernel.module.registered" in names
    assert "kernel.capability.granted" in names
    grant_event = next(item for item in events if item["name"] == "kernel.capability.granted")
    assert grant_event["payload"] == {
        "module_id": "audited",
        "capability": "storage.read",
    }


def test_kernel_event_journal_enforces_limit(tmp_path) -> None:
    kernel = Kernel(tmp_path / "events-limit.sqlite3")
    with pytest.raises(ValueError):
        kernel.list_events(0)
    with pytest.raises(ValueError):
        kernel.list_events(501)


def test_registry_requires_disabled_module_and_no_dependents_for_removal() -> None:
    registry = ModuleRegistry()
    registry.register(ExampleModule("base"))
    registry.register(ExampleModule("child"), dependencies=("base",))
    with pytest.raises(ValueError, match="dependent modules"):
        registry.unregister("base")
    registry.enable("base")
    with pytest.raises(ValueError, match="disable"):
        registry.unregister("base")
    registry.disable("base")
    registry.unregister("child")
    registry.unregister("base")
    assert registry.list_modules() == []


def test_kernel_unregister_removes_persisted_module_and_grants(tmp_path) -> None:
    database = tmp_path / "unregister.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("temporary", "1.0.0")
    kernel.grant_capability("temporary", "storage.read")
    kernel.unregister_module("temporary")

    restored = Kernel(database)
    assert restored.registry.get("temporary") is None
    assert not restored.policy.is_allowed("temporary", "storage.read")
    assert any(event["name"] == "kernel.module.unregistered" for event in restored.list_events())


def test_kernel_capability_gate_requires_enabled_module_and_explicit_grant(tmp_path) -> None:
    kernel = Kernel(tmp_path / "capability-gate.sqlite3")
    kernel.register_module("guarded", "1.0.0")

    with pytest.raises(PermissionError, match="not enabled"):
        kernel.require_capability("guarded", "storage.read")

    kernel.enable_module("guarded")
    with pytest.raises(PermissionError, match="not granted"):
        kernel.require_capability("guarded", "storage.read")

    kernel.grant_capability("guarded", "storage.read")
    assert kernel.require_capability("guarded", "storage.read") is None
    names = [event["name"] for event in kernel.list_events()]
    assert names.count("kernel.capability.denied") == 2
    assert "kernel.capability.authorized" in names


def test_kernel_capability_gate_rejects_unknown_module_and_audits_denial(tmp_path) -> None:
    kernel = Kernel(tmp_path / "unknown-module-gate.sqlite3")
    with pytest.raises(PermissionError, match="unknown module"):
        kernel.require_capability("missing", "network.http")
    event = kernel.list_events()[0]
    assert event["name"] == "kernel.capability.denied"
    assert event["payload"]["reason"] == "unknown_module"



def test_kernel_store_tracks_schema_version_and_is_idempotent(tmp_path) -> None:
    database = tmp_path / "schema.sqlite3"
    store = KernelStore(database)
    assert store.schema_version == 1
    assert KernelStore(database).schema_version == 1


def test_kernel_store_adopts_existing_unversioned_database(tmp_path) -> None:
    database = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """CREATE TABLE kernel_modules (
                module_id TEXT PRIMARY KEY,
                version TEXT NOT NULL,
                state TEXT NOT NULL,
                dependencies TEXT NOT NULL DEFAULT '[]'
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_modules(module_id, version, state) VALUES (?, ?, ?)",
            ("legacy", "1.0.0", "registered"),
        )

    store = KernelStore(database)
    assert store.schema_version == 1
    assert store.list_modules()[0]["module_id"] == "legacy"


def test_kernel_store_rejects_database_from_newer_schema(tmp_path) -> None:
    database = tmp_path / "future.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """CREATE TABLE kernel_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_schema_migrations(version, applied_at) VALUES (?, ?)",
            (999, "future"),
        )

    with pytest.raises(RuntimeError, match="newer than supported"):
        KernelStore(database)

    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert tables == {"kernel_schema_migrations"}
