"""OMEGA central control-plane regression tests."""

import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.kernel import Kernel, ModuleState
from worldcore.omega import OmegaControlPlane


def test_omega_registers_and_enables_persistent_control_authority(tmp_path):
    database = tmp_path / "omega.sqlite3"
    kernel = Kernel(database)
    omega = OmegaControlPlane(kernel)

    authority = kernel.registry.get(OmegaControlPlane.module_id)
    assert authority is not None
    assert authority.state is ModuleState.ENABLED
    assert omega.status()["authority"]["module_id"] == "worldcore.omega"

    restored = Kernel(database)
    assert restored.registry.get("worldcore.omega").state is ModuleState.ENABLED


def test_omega_status_reports_modules_and_does_not_claim_production_readiness(tmp_path):
    kernel = Kernel(tmp_path / "omega-status.sqlite3")
    kernel.register_module("worldcore.identity", "1.0.0")
    omega = OmegaControlPlane(kernel)

    report = omega.status()
    assert report["module_count"] == 2
    assert report["enabled_count"] == 1
    assert report["production_ready"] is False
    assert report["agent_count"] == 40
    assert report["agent_fleet"]["execution_mode"] == "durable_sqlite_queue_explicit_handler_adapter_required"
    assert report["agent_fleet"]["durable_storage"] is True
    assert report["readiness"] == "development"
    assert report["module_execution_mode"] == "declarative_metadata_only"


def test_omega_binds_and_reports_initialized_services(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-services.sqlite3"))
    service = object()
    omega.bind_services({"kernel_store": service, "ai_orchestrator": service})

    report = omega.status()
    assert report["service_count"] == 2
    assert report["initialized_service_count"] == 2
    assert report["services"]["kernel_store"]["initialized"] is True
    assert report["services"]["kernel_store"]["implementation"] == "object"


def test_omega_rejects_missing_or_invalid_service_bindings(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-invalid-services.sqlite3"))
    with pytest.raises(ValueError, match="not initialized"):
        omega.bind_services({"auth": None})
    with pytest.raises(ValueError, match="alphanumeric"):
        omega.bind_services({"bad-name": object()})


def test_omega_controls_module_lifecycle(tmp_path):
    kernel = Kernel(tmp_path / "omega-lifecycle.sqlite3")
    kernel.register_module("worldcore.identity", "1.0.0")
    omega = OmegaControlPlane(kernel)

    assert omega.enable_module("worldcore.identity").state is ModuleState.ENABLED
    assert omega.disable_module("worldcore.identity").state is ModuleState.DISABLED


def test_omega_routes_plugin_lifecycle_and_permissions_through_plugin_engine(tmp_path):
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    omega.register_plugin(PluginManifest(
        plugin_id="example.plugin",
        version="1.0.0",
        permissions=("storage.read",),
    ))

    assert omega.enable_module("example.plugin").state is ModuleState.ENABLED
    assert omega.grant_capability("example.plugin", "storage.read") is True
    assert kernel.policy.is_allowed("example.plugin", "storage.read")
    assert omega.revoke_capability("example.plugin", "storage.read") is True
    assert not kernel.policy.is_allowed("example.plugin", "storage.read")
    assert omega.disable_module("example.plugin").state is ModuleState.DISABLED

    restored_kernel = Kernel(tmp_path / "omega-plugin.sqlite3")
    restored_plugins = PluginEngine(restored_kernel.registry, restored_kernel.policy)
    for saved in restored_kernel.store.list_plugin_manifests():
        restored_plugins.restore_manifest(PluginManifest(
            plugin_id=saved["plugin_id"],
            version=saved["version"],
            description=saved["description"],
            permissions=tuple(saved["permissions"]),
        ))
    restored_omega = OmegaControlPlane(restored_kernel)
    restored_omega.bind_services({"plugin_engine": restored_plugins})
    assert restored_plugins.get("example.plugin")["state"] == "disabled"
    audit_names = [item["name"] for item in restored_kernel.list_events()]
    assert "kernel.plugin.registered" in audit_names
    assert "kernel.plugin.enabled" in audit_names
    assert "kernel.plugin.disabled" in audit_names
    assert "kernel.capability.granted" in audit_names
    assert "kernel.capability.revoked" in audit_names
    assert restored_kernel.audit_integrity()["ok"] is True


def test_omega_rejects_plugin_permissions_not_declared_in_manifest(tmp_path):
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin-permissions.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    omega.register_plugin(PluginManifest(
        plugin_id="example.plugin",
        version="1.0.0",
        permissions=("storage.read",),
    ))

    with pytest.raises(ValueError, match="not declared"):
        omega.grant_capability("example.plugin", "network.http")


def test_omega_cannot_disable_its_own_authority(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-self.sqlite3"))
    with pytest.raises(ValueError, match="cannot disable"):
        omega.disable_module("worldcore.omega")
    with pytest.raises(ValueError, match="cannot disable"):
        omega.enable_module("worldcore.omega")


def test_omega_rejects_lifecycle_requests_when_authority_is_disabled(tmp_path):
    kernel = Kernel(tmp_path / "omega-disabled.sqlite3")
    omega = OmegaControlPlane(kernel)
    kernel.disable_module("worldcore.omega")

    with pytest.raises(RuntimeError, match="not enabled"):
        omega.enable_module("worldcore.identity")


def test_omega_reports_all_pinned_external_components_without_claiming_runtime_integration(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-components.sqlite3"))
    report = omega.status()

    assert report["external_component_count"] == 11
    components = report["external_components"]
    assert len(components) == 11
    assert {item["repository"] for item in components} >= {
        "Pico",
        "CLINICAL-DOCUMENTATION-INTEGRITY-LAYER",
        "omega-repair-guardian",
        "cz",
    }
    assert all(item["commit"] and item["integration_state"] for item in components)
    assert any(item["integration_state"] == "private_bridge_not_connected" for item in components)



def test_omega_api_is_the_central_module_and_plugin_control_surface(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "test-omega-admin-token")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    application = create_app(tmp_path / "omega-api.sqlite3")
    client = TestClient(
        application,
        headers={"Authorization": "Bearer test-omega-admin-token"},
    )

    status = client.get("/omega/status")
    assert status.status_code == 200
    report = status.json()
    assert report["authority"]["module_id"] == "worldcore.omega"
    assert report["external_component_count"] == 11
    assert report["service_count"] >= 15

    registered = client.post(
        "/kernel/modules",
        json={"module_id": "worldcore.api-test", "version": "1.0.0", "dependencies": []},
    )
    assert registered.status_code == 201
    assert client.post("/kernel/modules/worldcore.api-test/enable").status_code == 200
    assert client.post("/kernel/modules/worldcore.api-test/disable").status_code == 200
    assert client.delete("/kernel/modules/worldcore.api-test").status_code == 200

    plugin = client.post(
        "/plugins",
        json={
            "plugin_id": "worldcore.api-plugin",
            "version": "1.0.0",
            "description": "API integration test",
            "permissions": ["storage.read"],
        },
    )
    assert plugin.status_code == 201
    assert client.post(
        "/plugins/worldcore.api-plugin/permissions/grant",
        json={"permission": "storage.read"},
    ).status_code == 200
    assert client.post("/plugins/worldcore.api-plugin/enable").status_code == 200
    assert client.post("/plugins/worldcore.api-plugin/disable").status_code == 200
    assert client.post(
        "/plugins/worldcore.api-plugin/permissions/revoke",
        json={"permission": "storage.read"},
    ).status_code == 200
    assert client.delete("/plugins/worldcore.api-plugin").status_code == 200


def test_omega_plugin_registration_rolls_back_if_audit_commit_fails(tmp_path):
    import sqlite3
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin-atomic-register.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_plugin_audit BEFORE INSERT ON kernel_audit_log
               WHEN NEW.action = 'kernel.plugin.registered'
               BEGIN SELECT RAISE(ABORT, 'injected plugin audit failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected plugin audit failure"):
        omega.register_plugin(PluginManifest("atomic.plugin", "1.0.0"))

    assert plugins.get("atomic.plugin") is None
    assert kernel.registry.get("atomic.plugin") is None
    assert kernel.store.list_plugin_manifests() == []
    assert kernel.store.list_modules() == [
        {"module_id": "worldcore.omega", "version": "1.0.0",
         "state": "enabled", "dependencies": ()}
    ]


def test_omega_plugin_permission_rolls_back_if_audit_commit_fails(tmp_path):
    import sqlite3
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin-atomic-grant.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    omega.register_plugin(PluginManifest(
        "atomic.plugin", "1.0.0", permissions=("storage.read",)
    ))
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_plugin_grant_audit BEFORE INSERT ON kernel_audit_log
               WHEN NEW.action = 'kernel.capability.granted'
               BEGIN SELECT RAISE(ABORT, 'injected plugin grant audit failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected plugin grant audit failure"):
        omega.grant_capability("atomic.plugin", "storage.read")

    assert not kernel.policy.is_allowed("atomic.plugin", "storage.read")
    assert kernel.store.list_grants() == []


def test_omega_plugin_unregistration_rolls_back_engine_and_database_on_audit_failure(tmp_path):
    import sqlite3
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin-atomic-unregister.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    omega.register_plugin(PluginManifest(
        "atomic.plugin", "1.0.0", permissions=("storage.read",)
    ))
    omega.grant_capability("atomic.plugin", "storage.read")
    omega.enable_module("atomic.plugin")
    omega.disable_module("atomic.plugin")
    published = []
    kernel.events.subscribe("kernel.plugin.unregistered", published.append)
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_plugin_unregistration BEFORE INSERT ON kernel_audit_log
               WHEN NEW.action = 'kernel.plugin.unregistered'
               BEGIN SELECT RAISE(ABORT, 'injected plugin unregister audit failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected plugin unregister audit failure"):
        omega.unregister_module("atomic.plugin")

    assert plugins.get("atomic.plugin")["state"] == "disabled"
    assert kernel.policy.is_allowed("atomic.plugin", "storage.read")
    assert len(kernel.store.list_plugin_manifests()) == 1
    assert len(kernel.store.list_modules()) == 2
    assert kernel.store.list_grants() == [("atomic.plugin", "storage.read")]
    assert published == []


def test_omega_plugin_enable_rolls_back_if_audit_commit_fails(tmp_path):
    import sqlite3
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-plugin-atomic-enable.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})
    omega.register_plugin(PluginManifest("atomic.plugin", "1.0.0"))
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """CREATE TRIGGER reject_plugin_enable BEFORE INSERT ON kernel_audit_log
               WHEN NEW.action = 'kernel.plugin.enabled'
               BEGIN SELECT RAISE(ABORT, 'injected plugin enable audit failure'); END"""
        )

    with pytest.raises(sqlite3.IntegrityError, match="injected plugin enable audit failure"):
        omega.enable_module("atomic.plugin")

    assert plugins.get("atomic.plugin")["state"] == "registered"
    assert kernel.store.list_modules()[-1]["state"] == "registered"


def test_omega_submits_and_runs_persistent_agent_tasks(tmp_path):
    async def scenario():
        kernel = Kernel(tmp_path / "omega-agent-tasks.sqlite3")
        omega = OmegaControlPlane(kernel)

        async def handler(task, agent):
            return {"task_id": task.task_id, "agent_id": agent.agent_id}

        omega.agent_fleet.register_handler("agent-15", handler)
        queued = await omega.submit_agent_task(
            "omega-task-1", "agent-15", "Run quality verification"
        )
        assert queued.state.value == "queued"
        completed = await omega.run_agent_tasks()
        assert len(completed) == 1
        assert completed[0].state.value == "succeeded"
        assert omega.list_agent_tasks()[0]["result"] == {
            "task_id": "omega-task-1", "agent_id": "agent-15"
        }
        restored = OmegaControlPlane(Kernel(tmp_path / "omega-agent-tasks.sqlite3"))
        assert restored.list_agent_tasks()[0]["state"] == "succeeded"

    import asyncio
    asyncio.run(scenario())


def test_omega_lifecycle_audit_records_control_plane_actor(tmp_path):
    kernel = Kernel(tmp_path / "omega-actor-audit.sqlite3")
    omega = OmegaControlPlane(kernel)
    omega.register_module("worldcore.actor-test", "1.0.0")
    omega.enable_module("worldcore.actor-test")
    omega.grant_capability("worldcore.actor-test", "audit.read")

    entries = {
        item["action"]: item
        for item in kernel.list_audit(50)
        if item["payload"].get("module_id") == "worldcore.actor-test"
    }
    assert entries["kernel.module.registered"]["actor_id"] == "omega"
    assert entries["kernel.module.enabled"]["actor_id"] == "omega"
    assert entries["kernel.capability.granted"]["actor_id"] == "omega"

def test_omega_status_uses_one_consistent_agent_and_component_snapshot(tmp_path, monkeypatch):
    import worldcore.omega as omega_module

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-status-snapshot.sqlite3"))
    agent_calls = 0
    component_calls = 0
    original_agent_status = omega.agent_fleet.status
    original_components = omega_module.list_pinned_components

    def counted_agent_status():
        nonlocal agent_calls
        agent_calls += 1
        return original_agent_status()

    def counted_components():
        nonlocal component_calls
        component_calls += 1
        return original_components()

    monkeypatch.setattr(omega.agent_fleet, "status", counted_agent_status)
    monkeypatch.setattr(omega_module, "list_pinned_components", counted_components)

    report = omega.status()

    assert agent_calls == 1
    assert component_calls == 1
    assert report["agent_count"] == len(report["agent_fleet"]["agents"])
    assert report["external_component_count"] == len(report["external_components"])

def test_omega_close_releases_agent_task_database_connection(tmp_path):
    import sqlite3

    omega = OmegaControlPlane(Kernel(tmp_path / "omega-close.sqlite3"))
    connection = omega.agent_fleet.store._connection

    omega.close()

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")
