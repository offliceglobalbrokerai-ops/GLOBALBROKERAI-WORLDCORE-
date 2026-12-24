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



def test_kernel_rolls_back_module_registration_when_persistence_fails(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "rollback-register.sqlite3")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "save_module_with_event", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.register_module("rollback", "1.0.0")
    assert kernel.registry.get("rollback") is None


def test_kernel_rolls_back_module_state_when_persistence_fails(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "rollback-state.sqlite3")
    kernel.register_module("rollback", "1.0.0")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "save_module_with_event", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.enable_module("rollback")
    assert kernel.registry.get("rollback").state is ModuleState.REGISTERED


def test_kernel_rolls_back_capability_grant_when_persistence_fails(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "rollback-grant.sqlite3")
    kernel.register_module("rollback", "1.0.0")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "save_grant", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.grant_capability("rollback", "storage.read")
    assert not kernel.policy.is_allowed("rollback", "storage.read")


def test_kernel_restores_capability_when_revoke_persistence_fails(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "rollback-revoke.sqlite3")
    kernel.register_module("rollback", "1.0.0")
    kernel.grant_capability("rollback", "storage.read")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "delete_grant", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.revoke_capability("rollback", "storage.read")
    assert kernel.policy.is_allowed("rollback", "storage.read")


def test_kernel_restores_module_and_grants_when_unregister_persistence_fails(
    tmp_path, monkeypatch,
):
    kernel = Kernel(tmp_path / "rollback-unregister.sqlite3")
    kernel.register_module("rollback", "1.0.0")
    kernel.grant_capability("rollback", "storage.read")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "delete_module_with_event", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.unregister_module("rollback")
    assert kernel.registry.get("rollback") is not None
    assert kernel.policy.is_allowed("rollback", "storage.read")


def test_event_bus_dispatches_remaining_handlers_before_reraising_error():
    bus = EventBus()
    received = []

    def fail(_event):
        raise RuntimeError("first handler failed")

    bus.subscribe("dispatch", fail)
    bus.subscribe("dispatch", received.append)
    event = Event(name="dispatch")

    with pytest.raises(RuntimeError, match="first handler failed"):
        bus.publish(event)
    assert received == [event]



def test_kernel_serializes_concurrent_capability_changes(tmp_path, monkeypatch):
    from threading import Event, Thread

    kernel = Kernel(tmp_path / "serialized-capabilities.sqlite3")
    kernel.register_module("serialized", "1.0.0")
    save_entered = Event()
    allow_save = Event()
    original_save = kernel.store.save_grant

    def delayed_save(module_id, capability):
        save_entered.set()
        assert allow_save.wait(timeout=2)
        original_save(module_id, capability)

    monkeypatch.setattr(kernel.store, "save_grant", delayed_save)
    grant_errors = []
    revoke_errors = []

    def grant():
        try:
            kernel.grant_capability("serialized", "storage.read")
        except Exception as exc:
            grant_errors.append(exc)

    def revoke():
        try:
            kernel.revoke_capability("serialized", "storage.read")
        except Exception as exc:
            revoke_errors.append(exc)

    grant_thread = Thread(target=grant)
    grant_thread.start()
    assert save_entered.wait(timeout=2)
    revoke_thread = Thread(target=revoke)
    revoke_thread.start()
    allow_save.set()
    grant_thread.join(timeout=2)
    revoke_thread.join(timeout=2)

    assert not grant_thread.is_alive()
    assert not revoke_thread.is_alive()
    assert grant_errors == []
    assert revoke_errors == []
    assert kernel.policy.is_allowed("serialized", "storage.read") is False
    assert ("serialized", "storage.read") not in kernel.store.list_grants()



def test_kernel_restores_modules_when_dependency_sorts_after_dependent(tmp_path):
    database = tmp_path / "reverse-sorted-dependency.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("zbase", "1.0.0")
    kernel.register_module("achild", "1.0.0", ("zbase",))
    kernel.enable_module("zbase")
    kernel.enable_module("achild")

    restored = Kernel(database)
    modules = {item.module_id: item for item in restored.list_modules()}
    assert modules["zbase"].state is ModuleState.ENABLED
    assert modules["achild"].state is ModuleState.ENABLED
    assert modules["achild"].dependencies == ("zbase",)



def test_module_lifecycle_state_and_audit_commit_in_one_transaction(tmp_path):
    kernel = Kernel(tmp_path / "module-audit.sqlite3")
    kernel.register_module("atomic-module", "1.0.0")
    assert kernel.store.list_modules()[0]["state"] == "registered"
    assert kernel.list_audit()[0]["action"] == "kernel.module.registered"

    kernel.enable_module("atomic-module")
    assert kernel.store.list_modules()[0]["state"] == "enabled"
    assert kernel.list_audit()[0]["action"] == "kernel.module.enabled"

    kernel.disable_module("atomic-module")
    assert kernel.store.list_modules()[0]["state"] == "disabled"
    assert kernel.list_audit()[0]["action"] == "kernel.module.disabled"
    assert kernel.audit_integrity()["ok"] is True


def test_module_unregister_removes_metadata_and_audits_atomically(tmp_path):
    kernel = Kernel(tmp_path / "module-unregister-audit.sqlite3")
    kernel.register_module("remove-module", "1.0.0")
    kernel.grant_capability("remove-module", "storage.read")
    kernel.grant_tenant_capability("tenant.alpha", "remove-module", "storage.read")
    kernel.disable_module("remove-module")
    kernel.unregister_module("remove-module")

    assert kernel.registry.get("remove-module") is None
    assert kernel.store.list_modules() == []
    assert kernel.store.list_grants() == []
    assert kernel.store.list_tenant_grants() == []
    assert kernel.list_audit()[0]["action"] == "kernel.module.unregistered"
    assert kernel.audit_integrity()["ok"] is True



def test_tenant_grant_and_audit_roll_back_together_on_storage_failure(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "tenant-grant-rollback.sqlite3")
    kernel.register_module("rollback-tenant", "1.0.0")

    def fail(*_args, **_kwargs):
        raise OSError("database unavailable")

    monkeypatch.setattr(kernel.store, "mutate_tenant_grant_with_event", fail)
    with pytest.raises(OSError, match="database unavailable"):
        kernel.grant_tenant_capability(
            "tenant.alpha", "rollback-tenant", "plugin.execute"
        )
    assert not kernel.store.has_tenant_grant(
        "tenant.alpha", "rollback-tenant", "plugin.execute"
    )
    assert not any(
        item["action"] == "kernel.tenant_capability.granted"
        for item in kernel.list_audit()
    )


@pytest.mark.parametrize(
    ("module_id", "version", "dependencies"),
    [
        ("x" * 129, "1.0.0", ()),
        ("valid", " 1.0.0", ()),
        ("valid", "1.0.0 ", ()),
        ("valid", "1.0.0\\n", ()),
        ("valid", "x" * 101, ()),
        ("valid", "1.0.0", "base"),
        ("valid", "1.0.0", ("base", "base")),
        ("valid", "1.0.0", ("bad/module",)),
        ("valid", "1.0.0", ("x" * 129,)),
    ],
)
def test_registry_rejects_noncanonical_module_metadata(module_id, version, dependencies):
    registry = ModuleRegistry()
    with pytest.raises(ValueError):
        registry.register(
            ExampleModule(module_id=module_id, version=version),
            dependencies=dependencies,
        )


def test_registry_enforces_semantic_dependency_version_ranges():
    registry = ModuleRegistry()
    registry.register(ExampleModule("base", "1.4.2"))
    registry.register(
        ExampleModule("extension", "2.0.0"),
        dependencies=("base",),
        dependency_constraints={"base": "^1.2.0"},
    )
    registry.enable("base")
    assert registry.enable("extension").state is ModuleState.ENABLED


@pytest.mark.parametrize(
    ("dependency_version", "constraint"),
    [
        ("2.0.0", "^1.2.0"),
        ("1.2.9", "~1.2.0"),
        ("2.0.0", ">=1.0.0,<2.0.0"),
        ("0.3.0", "^0.2.0"),
    ],
)
def test_registry_rejects_incompatible_dependency_versions(dependency_version, constraint):
    registry = ModuleRegistry()
    registry.register(ExampleModule("base", dependency_version))
    registry.register(
        ExampleModule("extension", "1.0.0"),
        dependencies=("base",),
        dependency_constraints={"base": constraint},
    )
    registry.enable("base")
    with pytest.raises(ValueError, match="version constraints"):
        registry.enable("extension")


def test_registry_rejects_invalid_or_unbound_dependency_constraints():
    registry = ModuleRegistry()
    registry.register(ExampleModule("base", "1.0.0"))
    with pytest.raises(ValueError, match="declared dependencies"):
        registry.register(
            ExampleModule("extension", "1.0.0"),
            dependency_constraints={"base": "^1.0.0"},
        )
    with pytest.raises(ValueError, match="dependency constraint"):
        registry.register(
            ExampleModule("extension", "1.0.0"),
            dependencies=("base",),
            dependency_constraints={"base": "latest"},
        )


def test_dependency_version_constraints_survive_kernel_restart(tmp_path):
    database = tmp_path / "dependency-constraints.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("base", "1.4.2")
    kernel.register_module(
        "extension", "2.0.0", ("base",), {"base": "^1.2.0"}
    )
    kernel.enable_module("base")
    kernel.enable_module("extension")
    kernel.disable_module("extension")
    kernel.enable_module("extension")

    restored = Kernel(database)
    module = restored.registry.get("extension")
    assert module is not None
    assert dict(module.dependency_constraints) == {"base": "^1.2.0"}
    assert module.state is ModuleState.ENABLED


def test_module_capability_and_audit_event_commit_atomically(tmp_path, monkeypatch):
    kernel = Kernel(tmp_path / "module-grant-audit-atomic.sqlite3")
    kernel.register_module("atomic-grant", "1.0.0")

    def fail_audit(*_args, **_kwargs):
        raise OSError("audit storage unavailable")

    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_audit)
    with pytest.raises(OSError, match="audit storage unavailable"):
        kernel.grant_capability("atomic-grant", "storage.read")
    assert not kernel.policy.is_allowed("atomic-grant", "storage.read")
    assert ("atomic-grant", "storage.read") not in kernel.store.list_grants()


def test_kernel_recovers_stale_executions_under_recovery_lock(tmp_path, monkeypatch) -> None:
    kernel = Kernel(tmp_path / "recovery.sqlite3")
    kernel.store.create_execution(
        "stale-job", "tenant.example", "plugin.sample", "a" * 64,
        "2026-12-20T10:00:00+00:00",
    )
    acquired = []
    original_lock = kernel.store.exclusive_recovery_lock

    class TrackingLock:
        def __enter__(self):
            context = original_lock()
            context.__enter__()
            acquired.append(True)
            self.context = context
            return self

        def __exit__(self, exc_type, exc, traceback):
            return self.context.__exit__(exc_type, exc, traceback)

    monkeypatch.setattr(kernel.store, "exclusive_recovery_lock", TrackingLock)
    recovered = kernel.recover_interrupted_executions(
        "2026-12-20T11:00:00+00:00",
        older_than="2026-12-20T10:30:00+00:00",
    )

    assert recovered == 1
    assert acquired == [True]
    row = kernel.store.get_execution("stale-job")
    assert row["status"] == "interrupted"
    assert row["error_code"] == "process_restart"


def test_kernel_closes_store_when_restore_fails(monkeypatch) -> None:
    from worldcore.kernel.store import KernelStore

    closed_stores = []
    original_close = KernelStore.close

    def track_close(store):
        closed_stores.append(store)
        original_close(store)

    def fail_restore(self) -> None:
        raise RuntimeError("restore failed")

    monkeypatch.setattr(KernelStore, "close", track_close)
    monkeypatch.setattr(Kernel, "_restore", fail_restore)

    with pytest.raises(RuntimeError, match="restore failed"):
        Kernel(":memory:")

    assert len(closed_stores) == 1
    assert closed_stores[0]._closed is True


def test_kernel_context_manager_closes_and_rejects_reuse() -> None:
    with Kernel(":memory:") as kernel:
        assert kernel.list_modules() == []

    kernel.close()
    with pytest.raises(RuntimeError, match="kernel is closed"):
        kernel.list_modules()


def test_kernel_api_compatibility_blocks_activation_without_mutating_registration(tmp_path):
    kernel = Kernel(tmp_path / "kernel-api-compat.sqlite3")
    kernel.register_module("future-module", "2.0.0", kernel_api_constraint=">=2.0.0,<3.0.0")

    before = kernel.registry.get("future-module")
    with pytest.raises(ValueError, match="requires Kernel API"):
        kernel.enable_module("future-module")

    after = kernel.registry.get("future-module")
    assert after == before
    persisted = {item["module_id"]: item for item in kernel.store.list_modules()}
    assert persisted["future-module"]["state"] == "registered"
    assert persisted["future-module"]["kernel_api_constraint"] == ">=2.0.0,<3.0.0"


def test_kernel_api_compatibility_survives_restart_and_legacy_modules_default_to_any(tmp_path):
    database = tmp_path / "kernel-api-restart.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("legacy-module", "1.0.0")
    kernel.register_module("future-module", "2.0.0", kernel_api_constraint=">=2.0.0")
    kernel.store.save_module(
        "future-module", "2.0.0", "enabled", (), (), ">=2.0.0"
    )

    restored = Kernel(database)
    modules = {item.module_id: item for item in restored.list_modules()}
    assert modules["legacy-module"].kernel_api_constraint == "*"
    assert modules["future-module"].kernel_api_constraint == ">=2.0.0"
    assert modules["future-module"].state is ModuleState.REGISTERED
    persisted = {item["module_id"]: item for item in restored.store.list_modules()}
    assert persisted["future-module"]["state"] == "enabled"


def test_kernel_api_compatible_range_allows_activation(tmp_path):
    kernel = Kernel(tmp_path / "kernel-api-compatible.sqlite3")
    kernel.register_module("compatible-module", "1.0.0", kernel_api_constraint="^1.0.0")
    assert kernel.enable_module("compatible-module").state is ModuleState.ENABLED
    saved = {item["module_id"]: item for item in kernel.store.list_modules()}
    assert saved["compatible-module"]["kernel_api_constraint"] == "^1.0.0"
