"""Kernel runtime, persistence, lifecycle and security regression tests."""

from dataclasses import dataclass

import pytest

from worldcore.kernel import Event, EventBus, Kernel, ModuleRegistry, ModuleState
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


def test_kernel_records_attributed_idempotent_audit_events(tmp_path):
    kernel = Kernel(tmp_path / "attributed-audit.sqlite3")
    event_id = "stable-governance-event"
    payload = {"audit_event_id": event_id, "actor_id": "reviewer-123", "decision": "approve"}

    kernel.record_event("jurisdiction_rule.review_decided", payload,
                        actor_id="reviewer-123", event_id=event_id)
    kernel.record_event("jurisdiction_rule.review_decided", payload,
                        actor_id="reviewer-123", event_id=event_id)

    entries = [item for item in kernel.list_audit() if item["event_id"] == event_id]
    assert len(entries) == 1
    assert entries[0]["actor_id"] == "reviewer-123"
    assert kernel.audit_integrity()["ok"] is True

    with pytest.raises(ValueError, match="different audit content"):
        kernel.record_event("jurisdiction_rule.review_decided",
                            {**payload, "decision": "reject"},
                            actor_id="reviewer-123", event_id=event_id)



def test_kernel_register_rolls_back_registry_when_persistence_fails(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "register-rollback.sqlite3")

    def fail_save(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", fail_save)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.register_module("rollback.register", "1.0.0")
    assert kernel.registry.get("rollback.register") is None


@pytest.mark.parametrize("operation", ["enable", "disable"])
def test_kernel_lifecycle_rolls_back_registry_when_persistence_fails(
    tmp_path, monkeypatch, operation
):
    kernel = Kernel(tmp_path / f"{operation}-rollback.sqlite3")
    kernel.register_module("rollback.lifecycle", "1.0.0")
    if operation == "disable":
        kernel.enable_module("rollback.lifecycle")
    previous = kernel.registry.get("rollback.lifecycle").state

    def fail_save(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", fail_save)
    with pytest.raises(OSError, match="database unavailable"):
        getattr(kernel, f"{operation}_module")("rollback.lifecycle")
    assert kernel.registry.get("rollback.lifecycle").state is previous


@pytest.mark.parametrize("operation", ["grant", "revoke"])
def test_kernel_capability_mutation_rolls_back_policy_when_persistence_fails(
    tmp_path, monkeypatch, operation
):
    kernel = Kernel(tmp_path / f"{operation}-grant-rollback.sqlite3")
    kernel.register_module("rollback.permissions", "1.0.0")
    if operation == "revoke":
        kernel.grant_capability("rollback.permissions", "storage.read")

    def fail_write(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", fail_write)
    with pytest.raises(OSError, match="database unavailable"):
        getattr(kernel, f"{operation}_capability")(
            "rollback.permissions", "storage.read"
        )
    assert kernel.policy.is_allowed(
        "rollback.permissions", "storage.read"
    ) is (operation == "revoke")


def test_kernel_unregister_restores_module_and_grants_when_persistence_fails(
    tmp_path, monkeypatch
):
    kernel = Kernel(tmp_path / "unregister-rollback.sqlite3")
    kernel.register_module("rollback.unregister", "1.0.0")
    kernel.grant_capability("rollback.unregister", "storage.read")

    def fail_delete(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", fail_delete)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.unregister_module("rollback.unregister")

    restored = kernel.registry.get("rollback.unregister")
    assert restored is not None
    assert restored.state is ModuleState.REGISTERED
    assert kernel.policy.is_allowed("rollback.unregister", "storage.read")



def test_event_bus_subscribers_receive_isolated_payload_copies():
    bus = EventBus()
    observed = []

    def mutate(event):
        event.payload["value"] = "changed"

    bus.subscribe("kernel.isolated", mutate)
    bus.subscribe("kernel.isolated", observed.append)
    original = Event("kernel.isolated", {"value": "original"})

    assert bus.publish(original) == 2
    assert observed[0].payload == {"value": "original"}
    assert original.payload == {"value": "original"}


def test_registry_bounds_identifiers_versions_and_dependency_count():
    registry = ModuleRegistry()
    with pytest.raises(ValueError, match="128 characters"):
        registry.register(ExampleModule("a" * 129))
    with pytest.raises(ValueError, match="128 characters"):
        registry.register(ExampleModule("bounded", "v" * 129))
    with pytest.raises(ValueError, match="64 module identifiers"):
        registry.register(ExampleModule("too_many"), dependencies=tuple(
            f"dep{i}" for i in range(65)
        ))



def test_capability_check_is_serialized_with_revocation(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "capability-race.sqlite3")
    kernel.register_module("race_module", "1.0.0")
    kernel.enable_module("race_module")
    kernel.grant_capability("race_module", "storage.read")

    entered = []
    original = kernel.policy.is_allowed

    def observed(module_id, capability):
        entered.append(True)
        return original(module_id, capability)

    monkeypatch.setattr(kernel.policy, "is_allowed", observed)
    assert kernel.require_capability("race_module", "storage.read") is None
    assert entered == [True]
    assert kernel.revoke_capability("race_module", "storage.read") is True
    with pytest.raises(PermissionError, match="not granted"):
        kernel.require_capability("race_module", "storage.read")


def test_event_handler_failure_does_not_reverse_committed_kernel_mutation(tmp_path):
    kernel = Kernel(tmp_path / "post-commit-handler.sqlite3")

    def fail(_event):
        raise RuntimeError("consumer unavailable")

    kernel.events.subscribe("kernel.module.registered", fail)
    module = kernel.register_module("durable_module", "1.0.0")

    assert module.module_id == "durable_module"
    assert kernel.store.list_modules()[0]["module_id"] == "durable_module"
    status = kernel.event_delivery_status()
    assert status["ok"] is False
    assert status["recent_failures"][0]["event_name"] == "kernel.module.registered"


def test_kernel_event_rejects_non_json_and_oversized_payloads(tmp_path):
    kernel = Kernel(tmp_path / "event-validation.sqlite3")
    with pytest.raises(ValueError, match="finite JSON"):
        kernel.record_event("kernel.invalid", {"value": object()})
    with pytest.raises(ValueError, match="64 KiB"):
        kernel.record_event("kernel.large", {"value": "x" * (65 * 1024)})
    assert kernel.list_events() == []


def test_corrupt_audit_history_prevents_kernel_startup(tmp_path):
    database = tmp_path / "corrupt-startup.sqlite3"
    kernel = Kernel(database)
    kernel.record_event("kernel.startup.check", {"safe": True})
    event = kernel.list_events()[0]
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"safe":false}', event["event_id"]),
        )
    with pytest.raises(RuntimeError, match="startup refused"):
        Kernel(database)


def test_kernel_context_manager_closes_in_memory_store():
    with Kernel(":memory:") as kernel:
        kernel.register_module("context_module", "1.0.0")
    assert kernel.store._memory_connection is None


def test_resilient_event_delivery_continues_after_handler_failure(tmp_path):
    kernel = Kernel(tmp_path / "resilient-delivery.sqlite3")
    received = []

    def fail(_event):
        raise RuntimeError("first consumer failed")

    kernel.events.subscribe("kernel.module.registered", fail)
    kernel.events.subscribe("kernel.module.registered", received.append)
    kernel.register_module("delivered_module", "1.0.0")

    assert len(received) == 1
    assert received[0].payload["module_id"] == "delivered_module"
    assert kernel.event_delivery_status()["ok"] is False
    assert kernel.health.report()["checks"]["event_bus"]["ok"] is False


def test_kernel_reads_do_not_observe_uncommitted_registry_mutations(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "read-serialization.sqlite3")
    original_commit = kernel.commit_lifecycle_mutation

    def fail_commit(*args, **kwargs):
        raise OSError("injected commit failure")

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", fail_commit)
    with pytest.raises(OSError, match="injected commit failure"):
        kernel.register_module("transient_module", "1.0.0")
    assert kernel.list_modules() == []
    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", original_commit)
    kernel.register_module("stable_module", "1.0.0")
    assert [item.module_id for item in kernel.list_modules()] == ["stable_module"]


def test_kernel_registry_reads_wait_for_durable_mutation(tmp_path, monkeypatch):
    from threading import Event as ThreadEvent, Thread

    kernel = Kernel(tmp_path / "concurrent-read.sqlite3")
    commit_entered = ThreadEvent()
    allow_commit = ThreadEvent()
    read_finished = ThreadEvent()
    observed = []
    original_commit = kernel.commit_lifecycle_mutation

    def delayed_commit(*args, **kwargs):
        commit_entered.set()
        assert allow_commit.wait(2)
        return original_commit(*args, **kwargs)

    monkeypatch.setattr(kernel, "commit_lifecycle_mutation", delayed_commit)
    writer = Thread(target=lambda: kernel.register_module("atomic_read", "1.0.0"))
    writer.start()
    assert commit_entered.wait(1)

    def read_modules():
        observed.extend(kernel.list_modules())
        read_finished.set()

    reader = Thread(target=read_modules)
    reader.start()
    assert not read_finished.wait(0.05)
    allow_commit.set()
    writer.join(2)
    reader.join(2)

    assert not writer.is_alive()
    assert not reader.is_alive()
    assert [item.module_id for item in observed] == ["atomic_read"]


def test_capability_checks_validate_identifiers_before_audit(tmp_path):
    kernel = Kernel(tmp_path / "capability-input-validation.sqlite3")
    with pytest.raises(ValueError, match="module_id"):
        kernel.require_capability("../invalid", "files.read")
    with pytest.raises(ValueError, match="capability"):
        kernel.require_capability("valid_module", "../invalid")
    assert kernel.list_events() == []


def test_kernel_committed_event_dispatch_can_be_suppressed():
    kernel = Kernel(":memory:")
    received = []
    kernel.events.subscribe("kernel.test.not_committed", received.append)
    event = Event("kernel.test.not_committed", {})
    kernel.publish_committed_event(event, committed=False)
    assert received == []
    kernel.close()


def test_kernel_rejects_non_printable_actor_identifiers(tmp_path):
    kernel = Kernel(tmp_path / "actor-validation.sqlite3")
    with pytest.raises(ValueError, match="printable text"):
        kernel.record_event("kernel.actor.test", {}, actor_id="bad\nactor")
    with pytest.raises(ValueError, match="printable text"):
        kernel.commit_lifecycle_mutation(
            Event("kernel.actor.test", {}), ("unknown_operation",), actor_id="bad\nactor"
        )
    assert kernel.list_events() == []
