"""Kernel runtime, persistence, lifecycle and security regression tests."""

from dataclasses import dataclass
import sqlite3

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



def test_capability_check_is_serialized_with_concurrent_lifecycle_changes(tmp_path, monkeypatch):
    from threading import Event, Thread

    kernel = Kernel(tmp_path / "capability-serialization.sqlite3")
    kernel.register_module("serialized", "1.0.0")
    kernel.enable_module("serialized")
    kernel.grant_capability("serialized", "storage.read")

    check_entered = Event()
    allow_check = Event()
    disable_finished = Event()
    original_is_allowed = kernel.policy.is_allowed

    def blocking_is_allowed(module_id, capability):
        check_entered.set()
        assert allow_check.wait(timeout=2)
        return original_is_allowed(module_id, capability)

    monkeypatch.setattr(kernel.policy, "is_allowed", blocking_is_allowed)
    check_thread = Thread(
        target=kernel.require_capability,
        args=("serialized", "storage.read"),
    )
    disable_thread = Thread(
        target=lambda: (kernel.disable_module("serialized"), disable_finished.set()),
    )

    check_thread.start()
    assert check_entered.wait(timeout=2)
    disable_thread.start()
    assert not disable_finished.wait(timeout=0.05)

    allow_check.set()
    check_thread.join(timeout=2)
    disable_thread.join(timeout=2)

    assert not check_thread.is_alive()
    assert not disable_thread.is_alive()
    assert disable_finished.is_set()
    assert kernel.registry.get("serialized").state is ModuleState.DISABLED



def test_audit_corruption_fails_closed_for_kernel_mutations(tmp_path):
    database = tmp_path / "audit-corruption.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("trusted", "1.0.0")

    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE kernel_audit_log SET action='forged.action' WHERE event_id=("
            "SELECT event_id FROM kernel_audit_log ORDER BY audit_seq LIMIT 1)"
        )

    assert kernel.audit_integrity()["ok"] is False
    with pytest.raises(RuntimeError, match="audit integrity check failed"):
        kernel.register_module("must.not.persist", "1.0.0")
    assert kernel.registry.get("must.not.persist") is None
    with sqlite3.connect(database) as connection:
        persisted = connection.execute(
            "SELECT COUNT(*) FROM kernel_modules WHERE module_id=?",
            ("must.not.persist",),
        ).fetchone()[0]
    assert persisted == 0

    with pytest.raises(RuntimeError, match="audit integrity check failed"):
        kernel.record_event("kernel.test.after_corruption", {"attempted": True})
    with pytest.raises(RuntimeError, match="refusing startup"):
        Kernel(database)



def test_kernel_startup_fails_closed_when_sqlite_integrity_check_fails(
    tmp_path, monkeypatch
):
    from worldcore.kernel.store import KernelStore

    monkeypatch.setattr(
        KernelStore,
        "integrity_check",
        lambda self: {"ok": False, "integrity": "database disk image is malformed"},
    )

    with pytest.raises(RuntimeError, match="SQLite integrity check failed"):
        Kernel(tmp_path / "sqlite-integrity-failure.sqlite3")


def test_kernel_store_migrates_grants_to_foreign_key_with_cascade(tmp_path):
    from worldcore.kernel.store import KernelStore

    database = tmp_path / "legacy-grants.sqlite3"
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
            """CREATE TABLE kernel_grants (
                module_id TEXT NOT NULL,
                capability TEXT NOT NULL,
                PRIMARY KEY(module_id, capability)
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_modules VALUES (?, ?, ?, ?)",
            ("legacy.module", "1.0.0", "registered", "[]"),
        )
        connection.execute(
            "INSERT INTO kernel_grants VALUES (?, ?)",
            ("legacy.module", "storage.read"),
        )

    KernelStore(database)
    with sqlite3.connect(database) as connection:
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(kernel_grants)"
        ).fetchall()
        assert any(
            row[2] == "kernel_modules" and row[3] == "module_id"
            and row[4] == "module_id" and row[6].upper() == "CASCADE"
            for row in foreign_keys
        )
        assert connection.execute(
            "SELECT module_id, capability FROM kernel_grants"
        ).fetchall() == [("legacy.module", "storage.read")]
        connection.execute(
            "DELETE FROM kernel_modules WHERE module_id = ?", ("legacy.module",)
        )
        assert connection.execute("SELECT COUNT(*) FROM kernel_grants").fetchone()[0] == 0


def test_kernel_store_refuses_migration_with_orphaned_legacy_grants(tmp_path):
    from worldcore.kernel.store import KernelStore

    database = tmp_path / "orphan-grants.sqlite3"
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
            """CREATE TABLE kernel_grants (
                module_id TEXT NOT NULL,
                capability TEXT NOT NULL,
                PRIMARY KEY(module_id, capability)
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_grants VALUES (?, ?)",
            ("missing.module", "storage.read"),
        )

    with pytest.raises(sqlite3.IntegrityError):
        KernelStore(database)

    # A failed migration must roll back its temporary DDL as well as copied rows.
    with sqlite3.connect(database) as connection:
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        assert "kernel_grants_new" not in tables
        connection.execute("DELETE FROM kernel_grants WHERE module_id = ?", ("missing.module",))

    # Repairing the legacy data must allow a clean retry; no stale temp table remains.
    KernelStore(database)
    with sqlite3.connect(database) as connection:
        foreign_keys = connection.execute("PRAGMA foreign_key_list(kernel_grants)").fetchall()
        assert any(
            row[2] == "kernel_modules" and row[3] == "module_id"
            and row[4] == "module_id" and row[6].upper() == "CASCADE"
            for row in foreign_keys
        )


def test_kernel_store_rebuilds_foreign_key_without_cascade(tmp_path):
    from worldcore.kernel.store import KernelStore

    database = tmp_path / "non-cascading-grants.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """CREATE TABLE kernel_modules (
                module_id TEXT PRIMARY KEY,
                version TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('registered', 'enabled', 'disabled')),
                dependencies TEXT NOT NULL DEFAULT '[]'
            )"""
        )
        connection.execute(
            """CREATE TABLE kernel_grants (
                module_id TEXT NOT NULL,
                capability TEXT NOT NULL,
                PRIMARY KEY(module_id, capability),
                FOREIGN KEY(module_id) REFERENCES kernel_modules(module_id)
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_modules VALUES (?, ?, ?, ?)",
            ("legacy.module", "1.0.0", "registered", "[]"),
        )
        connection.execute(
            "INSERT INTO kernel_grants VALUES (?, ?)",
            ("legacy.module", "storage.read"),
        )

    KernelStore(database)
    with sqlite3.connect(database) as connection:
        foreign_keys = connection.execute(
            "PRAGMA foreign_key_list(kernel_grants)"
        ).fetchall()
        assert any(row[2] == "kernel_modules" and row[6].upper() == "CASCADE"
                   for row in foreign_keys)



@pytest.mark.parametrize("actor_id", ["", "   ", "x" * 201, None])
def test_kernel_rejects_invalid_audit_actor_identity(tmp_path, actor_id):
    kernel = Kernel(tmp_path / "invalid-audit-actor.sqlite3")

    with pytest.raises(ValueError, match="actor_id must be a non-empty string"):
        kernel.record_event(
            "kernel.test.invalid_actor", {"safe": True}, actor_id=actor_id
        )

    with pytest.raises(ValueError, match="actor_id must be a non-empty string"):
        kernel.register_module("invalid.actor.module", "1.0.0", actor_id=actor_id)

    assert kernel.registry.get("invalid.actor.module") is None
    assert kernel.list_events() == []
    assert kernel.audit_integrity()["ok"] is True



def test_kernel_health_never_reports_plugin_execution_as_available(tmp_path, monkeypatch):
    from worldcore.kernel import Kernel

    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", raising=False)
    kernel = Kernel(tmp_path / "health-sandbox-readiness.sqlite3")
    report = kernel.health.report()

    execution = report["checks"]["execution"]
    assert execution["availability"] == "unavailable"
    assert execution["execution_enabled"] is False
    assert execution["enforcement"] == "unverified"
    assert report["status"] == "healthy"



def test_kernel_store_event_replay_rejects_timestamp_change(tmp_path):
    from worldcore.kernel.store import KernelStore

    store = KernelStore(tmp_path / "event-replay-timestamp.sqlite3")
    event_id = "stable-event-id"
    payload = {"decision": "allow"}
    timestamp = "2026-12-23T00:00:00+00:00"

    assert store.append_event(
        event_id, "kernel.permission.checked", payload, timestamp, actor_id="operator"
    ) is True
    assert store.append_event(
        event_id, "kernel.permission.checked", payload, timestamp, actor_id="operator"
    ) is False

    with pytest.raises(ValueError, match="different audit content"):
        store.append_event(
            event_id,
            "kernel.permission.checked",
            payload,
            "2026-12-23T00:00:01+00:00",
            actor_id="operator",
        )

    assert store.audit_integrity()["ok"] is True
