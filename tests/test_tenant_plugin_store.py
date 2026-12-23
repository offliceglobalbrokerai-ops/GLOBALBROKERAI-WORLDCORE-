import threading
import time

import pytest

from worldcore.plugins.tenant_store import TenantPluginStore


def test_tenant_plugins_and_grants_are_isolated(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "crm.connector", "1.0.0", "CRM connector", ["crm.read", "crm.write"], "user-a")
    store.register("org-b", "crm.connector", "2.0.0", "Other CRM connector", ["crm.read"], "user-b")
    store.grant("org-a", "crm.connector", "crm.write", "user-a")
    assert store.get("org-a", "crm.connector")["granted_permissions"] == ["crm.write"]
    assert store.get("org-b", "crm.connector")["granted_permissions"] == []
    assert store.list_plugins("org-a")[0]["version"] == "1.0.0"
    assert store.list_plugins("org-b")[0]["version"] == "2.0.0"


def test_tenant_plugin_grants_require_declared_capability(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "user-a")
    with pytest.raises(ValueError):
        store.grant("org-a", "report.export", "admin.root", "user-a")
    with pytest.raises(KeyError):
        store.grant("org-b", "report.export", "reports.read", "user-b")


def test_tenant_plugin_audit_and_delete_are_scoped(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "billing.view", "1.0.0", "Billing view", ["billing.read"], "user-a")
    store.register("org-b", "billing.view", "1.0.0", "Billing view", ["billing.read"], "user-b")
    store.grant("org-a", "billing.view", "billing.read", "user-a")
    assert len(store.list_audit("org-a")) == 2
    org_b_events = store.list_audit("org-b")
    assert len(org_b_events) == 1
    assert org_b_events[0]["action"] == "registered"
    assert org_b_events[0]["actor_id"] == "user-b"
    store.delete("org-a", "billing.view", "user-a")
    assert store.get("org-a", "billing.view") is None
    assert store.get("org-b", "billing.view") is not None


@pytest.mark.parametrize(
    "tenant,plugin,version,description,permissions,actor",
    [
        (None, "plugin.one", "1.0", "x", [], "user"),
        ("org", [], "1.0", "x", [], "user"),
        ("org", "plugin.one", None, "x", [], "user"),
        ("org", "plugin.one", "1.0", None, [], "user"),
        ("org", "plugin.one", "1.0", "x", None, "user"),
        ("org", "plugin.one", "1.0", "x", [["bad"]], "user"),
        ("org", "plugin.one", "1.0", "x", ["read", "read"], "user"),
        ("org", "plugin.one", "1.0", "x", [], {}),
    ],
)
def test_register_rejects_malformed_metadata_without_type_errors(
    tmp_path, tenant, plugin, version, description, permissions, actor
):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    with pytest.raises(ValueError):
        store.register(tenant, plugin, version, description, permissions, actor)


@pytest.mark.parametrize(
    "tenant,plugin,permission,actor",
    [
        (None, "plugin.one", "read", "user"),
        ("org", [], "read", "user"),
        ("org", "plugin.one", [], "user"),
        ("org", "plugin.one", "read", None),
    ],
)
def test_grant_rejects_malformed_identity_and_permission(
    tmp_path, tenant, plugin, permission, actor
):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    with pytest.raises(ValueError):
        store.grant(tenant, plugin, permission, actor)


@pytest.mark.parametrize(
    "tenant,plugin,permission,actor",
    [
        (None, "plugin.one", "read", "user"),
        ("org", [], "read", "user"),
        ("org", "plugin.one", {}, "user"),
        ("org", "plugin.one", "read", None),
    ],
)
def test_revoke_rejects_malformed_identity_and_permission(
    tmp_path, tenant, plugin, permission, actor
):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    with pytest.raises(ValueError):
        store.revoke(tenant, plugin, permission, actor)


def test_delete_rejects_malformed_identity(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    with pytest.raises(ValueError):
        store.delete("org", [], "user")


def test_revoke_removes_grant_and_records_authenticated_actor(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")

    result = store.revoke("org-a", "report.export", "reports.read", "admin-b")

    assert result["granted_permissions"] == []
    event = store.list_audit("org-a")[0]
    assert event["action"] == "permission_revoked"
    assert event["permission"] == "reports.read"
    assert event["actor_id"] == "admin-b"


def test_revoke_rejects_permission_not_declared_by_plugin(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    with pytest.raises(ValueError, match="not declared"):
        store.revoke("org-a", "report.export", "system.root", "admin-a")
    assert store.get("org-a", "report.export")["granted_permissions"] == []
    assert [event["action"] for event in store.list_audit("org-a")] == ["registered"]


def test_repeated_grant_and_revoke_only_audit_actual_state_changes(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")

    store.grant("org-a", "report.export", "reports.read", "admin-a")
    store.grant("org-a", "report.export", "reports.read", "admin-b")
    events_after_duplicate_grant = store.list_audit("org-a")
    assert len(events_after_duplicate_grant) == 2
    assert sum(event["action"] == "permission_granted" for event in events_after_duplicate_grant) == 1

    store.revoke("org-a", "report.export", "reports.read", "admin-a")
    store.revoke("org-a", "report.export", "reports.read", "admin-b")
    events = store.list_audit("org-a")
    assert len(events) == 3
    revoked = [event for event in events if event["action"] == "permission_revoked"]
    assert len(revoked) == 1
    assert revoked[0]["actor_id"] == "admin-a"



def test_revoke_epoch_is_durable_across_store_instances(tmp_path):
    database = tmp_path / "plugins.sqlite"
    first = TenantPluginStore(database)
    second = TenantPluginStore(database)
    first.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    first.grant("org-a", "report.export", "reports.read", "admin-a")

    assert first.get_execution_generation("org-a", "report.export") == 0
    second.revoke("org-a", "report.export", "reports.read", "admin-b")

    assert first.get_execution_generation("org-a", "report.export") == 1
    assert second.get_execution_generation("org-a", "report.export") == 1


def test_repeated_revoke_does_not_increment_epoch_without_state_change(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    store.revoke("org-a", "report.export", "reports.read", "admin-a")
    store.revoke("org-a", "report.export", "reports.read", "admin-b")

    assert store.get_execution_generation("org-a", "report.export") == 1



def test_launch_guard_serializes_process_start_against_revoke(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    guard_entered = threading.Event()
    release_guard = threading.Event()
    revoke_finished = threading.Event()
    failures = []

    def hold_launch_guard():
        try:
            with store.execution_launch_guard("org-a", "report.export", "reports.read", 0):
                guard_entered.set()
                assert release_guard.wait(timeout=2)
        except Exception as exc:
            failures.append(exc)

    def revoke():
        try:
            store.revoke("org-a", "report.export", "reports.read", "admin-b")
        except Exception as exc:
            failures.append(exc)
        finally:
            revoke_finished.set()

    launcher = threading.Thread(target=hold_launch_guard)
    launcher.start()
    assert guard_entered.wait(timeout=2)

    revoker = threading.Thread(target=revoke)
    revoker.start()
    time.sleep(0.05)
    assert not revoke_finished.is_set(), "revoke must wait for the guarded Popen critical section"

    release_guard.set()
    launcher.join(timeout=2)
    revoker.join(timeout=2)
    assert not launcher.is_alive()
    assert not revoker.is_alive()
    assert not failures
    assert revoke_finished.is_set()
    assert store.get_execution_generation("org-a", "report.export") == 1
    assert store.get("org-a", "report.export")["granted_permissions"] == []


def test_launch_guard_rejects_stale_generation_and_missing_grant(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    store.revoke("org-a", "report.export", "reports.read", "admin-a")

    with pytest.raises(PermissionError, match="revoked or superseded"):
        with store.execution_launch_guard("org-a", "report.export", "reports.read", 0):
            pytest.fail("stale launch guard must not yield")



def test_running_authorization_probe_observes_revoke_from_second_store(tmp_path):
    database = tmp_path / "plugins.sqlite"
    first = TenantPluginStore(database)
    second = TenantPluginStore(database)
    first.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    first.grant("org-a", "report.export", "reports.read", "admin-a")

    assert first.is_execution_authorized("org-a", "report.export", "reports.read", 0)
    second.revoke("org-a", "report.export", "reports.read", "admin-b")
    assert not first.is_execution_authorized("org-a", "report.export", "reports.read", 0)



def test_running_authorization_probe_has_bounded_database_lock_wait(tmp_path):
    import sqlite3

    database = tmp_path / "plugins.sqlite"
    store = TenantPluginStore(database)
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    blocker = sqlite3.connect(database, timeout=1)
    blocker.execute("BEGIN IMMEDIATE")
    started = time.monotonic()
    try:
        with pytest.raises(sqlite3.OperationalError):
            store.is_execution_authorized("org-a", "report.export", "reports.read", 0)
    finally:
        blocker.rollback()
        blocker.close()
    assert time.monotonic() - started < 1.0



def test_process_registration_is_atomic_with_launch_guard(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")

    with store.execution_launch_guard("org-a", "report.export", "reports.read", 0) as db:
        store.register_execution(
            execution_id="exec-1", tenant_id="org-a", plugin_id="report.export",
            pid=1234, process_group=1234, start_ticks=99, uid=1000,
            owner_pid=1200, owner_start_ticks=88, owner_uid=1000,
            machine_id="machine-a", boot_id="boot-a",
            permission="reports.read", generation=0, db=db,
        )
    rows = store.list_host_executions("machine-a")
    assert [row["execution_id"] for row in rows] == ["exec-1"]
    assert store.remove_execution("exec-1")
    assert store.list_host_executions("machine-a") == []


def test_process_registration_rejects_revoked_grant(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register("org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a")
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    store.revoke("org-a", "report.export", "reports.read", "admin-a")
    with pytest.raises(PermissionError, match="revocation"):
        store.register_execution(
            execution_id="exec-stale", tenant_id="org-a", plugin_id="report.export",
            pid=1234, process_group=1234, start_ticks=99, uid=1000,
            owner_pid=1200, owner_start_ticks=88, owner_uid=1000,
            machine_id="machine-a", boot_id="boot-a",
            permission="reports.read", generation=0,
        )

def test_delete_and_reregister_fences_old_execution_generation(tmp_path):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    store.register(
        "org-a", "report.export", "1.0.0", "Export", ["reports.read"], "owner-a"
    )
    store.grant("org-a", "report.export", "reports.read", "admin-a")
    old_generation = store.get_execution_generation("org-a", "report.export")
    assert old_generation == 0
    assert store.is_execution_authorized(
        "org-a", "report.export", "reports.read", old_generation
    )

    assert store.delete("org-a", "report.export", "admin-a")
    assert store.get_execution_generation("org-a", "report.export") == 1

    store.register(
        "org-a", "report.export", "2.0.0", "Re-registered export",
        ["reports.read"], "owner-b",
    )
    store.grant("org-a", "report.export", "reports.read", "admin-b")

    assert not store.is_execution_authorized(
        "org-a", "report.export", "reports.read", old_generation
    )
    assert store.is_execution_authorized(
        "org-a", "report.export", "reports.read", 1
    )
    with pytest.raises(PermissionError, match="revoked or superseded"):
        with store.execution_launch_guard(
            "org-a", "report.export", "reports.read", old_generation
        ):
            pytest.fail("an execution from the deleted plugin generation must stay fenced")

def test_tenant_plugin_schema_initialization_rolls_back_on_migration_failure(tmp_path):
    import sqlite3

    database = tmp_path / "plugins.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE VIEW tenant_plugin_executions AS SELECT 1 AS placeholder"
        )

    with pytest.raises(sqlite3.OperationalError):
        TenantPluginStore(database)

    with sqlite3.connect(database) as connection:
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert "tenant_plugins" not in tables
    assert "tenant_plugin_grants" not in tables


@pytest.mark.parametrize("timeout", [True, -1, 60.1, float("nan"), float("inf")])
def test_tenant_plugin_store_rejects_invalid_database_timeouts(tmp_path, timeout):
    store = TenantPluginStore(tmp_path / "plugins.sqlite")
    with pytest.raises(ValueError, match="database timeout"):
        store._connect(timeout_seconds=timeout)

