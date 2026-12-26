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
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    application = create_app(tmp_path / "omega-api.sqlite3")
    client = TestClient(application)

    registered = client.post(
        "/auth/register",
        json={
            "email": "omega-status@example.test",
            "display_name": "OMEGA Status",
            "password": "test-password-12345",
        },
    )
    assert registered.status_code == 201
    login = client.post(
        "/auth/login",
        json={
            "email": "omega-status@example.test",
            "password": "test-password-12345",
        },
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    status = client.get(
        "/omega/status",
        headers={"Authorization": f"Bearer {token}"},
    )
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


def test_omega_plugin_commit_is_not_reported_failed_by_subscriber_exception(tmp_path):
    from worldcore.plugins import PluginEngine, PluginManifest

    kernel = Kernel(tmp_path / "omega-post-commit-delivery.sqlite3")
    plugins = PluginEngine(kernel.registry, kernel.policy)
    omega = OmegaControlPlane(kernel)
    omega.bind_services({"plugin_engine": plugins})

    def fail(_event):
        raise RuntimeError("consumer failed after commit")

    kernel.events.subscribe("kernel.plugin.registered", fail)
    registered = omega.register_plugin(PluginManifest("durable.plugin", "1.0.0"))

    assert registered.plugin_id == "durable.plugin"
    assert plugins.get("durable.plugin") is not None
    assert kernel.store.list_plugin_manifests()[0]["plugin_id"] == "durable.plugin"
    assert kernel.event_delivery_status()["ok"] is False



def test_omega_central_brain_routes_objective_and_never_authorizes_execution(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-brain.sqlite3"))
    plan = omega.plan_objective("Review the frontend panel and its API integration")

    assert plan["domain"] == "api"
    assert plan["decision"] == "plan_ready_for_review"
    assert plan["execution_authorized"] is False
    assert plan["steps"][0]["owner_agent_id"] == "agent-11"
    assert plan["steps"][2]["owner_agent_id"] == "agent-40"


def test_omega_central_brain_flags_irreversible_actions_for_human_approval(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-brain-risk.sqlite3"))
    plan = omega.plan_objective("Delete the production database")

    assert plan["risk_level"] == "high"
    assert plan["approval_required"] is True
    assert plan["decision"] == "requires_human_approval"
    assert plan["execution_authorized"] is False
    assert plan["steps"][2]["requires_human_approval"] is True


def test_omega_central_brain_rejects_empty_or_oversized_objectives(tmp_path):
    omega = OmegaControlPlane(Kernel(tmp_path / "omega-brain-validation.sqlite3"))
    with pytest.raises(ValueError, match="must not be empty"):
        omega.plan_objective("   ")
    with pytest.raises(ValueError, match="at most 4000"):
        omega.plan_objective("x" * 4001)


def test_omega_central_brain_api_returns_reviewable_plan(tmp_path):
    client = TestClient(create_app(database_path=str(tmp_path / "omega-brain-api.sqlite3")))
    response = client.post(
        "/omega/brain/plan",
        json={"objective": "Review security incident response"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["domain"] == "security"
    assert payload["execution_authorized"] is False



def test_omega_agent_task_execution_is_tenant_scoped(tmp_path):
    import asyncio

    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "omega-agent-tenant.sqlite3"))

        async def handler(task, agent):
            return {"task_id": task.task_id, "tenant_id": task.tenant_id}

        omega.agent_fleet.register_handler("agent-15", handler)
        await omega.submit_agent_task(
            "agent-task-a", "agent-15", "Tenant A objective", tenant_id="tenant-A"
        )
        await omega.submit_agent_task(
            "agent-task-b", "agent-15", "Tenant B objective", tenant_id="tenant-B"
        )

        completed = await omega.run_agent_tasks(tenant_id="tenant-A")
        assert [item.task_id for item in completed] == ["agent-task-a"]
        assert completed[0].tenant_id == "tenant-A"
        assert omega.list_agent_tasks("tenant-B")[0]["state"] == "queued"
        assert omega.list_agent_tasks("tenant-A")[0]["state"] == "succeeded"

    asyncio.run(scenario())


def test_omega_workflow_dispatch_keeps_agent_tasks_in_workflow_tenant(tmp_path):
    import asyncio

    async def scenario():
        omega = OmegaControlPlane(Kernel(tmp_path / "omega-workflow-agent-tenant.sqlite3"))

        async def handler(task, agent):
            return {"task_id": task.task_id, "tenant_id": task.tenant_id}

        for agent in omega.agent_fleet.status()["agents"]:
            omega.agent_fleet.register_handler(agent["agent_id"], handler)

        workflow = omega.create_agent_workflow(
            "Prepare a testable software delivery plan",
            tenant_id="tenant-A",
        )
        workflow_id = workflow["workflow_id"]
        omega.approve_agent_workflow(
            workflow_id, "tenant-A-approver", tenant_id="tenant-A"
        )
        dispatched = await omega.dispatch_agent_workflow(
            workflow_id, tenant_id="tenant-A"
        )
        tenant_a_tasks = omega.list_agent_tasks("tenant-A")
        assert tenant_a_tasks
        assert all(item["tenant_id"] == "tenant-A" for item in tenant_a_tasks)
        assert omega.list_agent_tasks("tenant-B") == []
        assert dispatched["workflow_id"] == workflow_id
        with pytest.raises(KeyError):
            await omega.dispatch_agent_workflow(
                workflow_id, tenant_id="tenant-B"
            )

    asyncio.run(scenario())



def test_workflow_store_mutations_require_matching_tenant(tmp_path):
    from worldcore.omega_coordination import OmegaWorkflowStore

    store = OmegaWorkflowStore(tmp_path / "workflow-tenant.sqlite3")
    store.create(
        {
            "workflow_id": "workflow-tenant-a",
            "tenant_id": "tenant-a",
            "objective": "tenant scoped workflow",
            "domain": "general",
            "risk_level": "low",
            "status": "queued",
            "approval_required": False,
            "plan": {},
        },
        [
            {
                "step_id": "step-1",
                "sequence": 0,
                "title": "First step",
                "agent_id": "agent-1",
                "purpose": "test",
                "depends_on": [],
                "contract": {},
                "state": "ready",
                "max_attempts": 3,
            }
        ],
    )

    with pytest.raises(KeyError, match="Workflow not found"):
        store.set_workflow(
            "workflow-tenant-a", "cancelled", tenant_id="tenant-b"
        )
    with pytest.raises(KeyError, match="Workflow step not found"):
        store.set_step(
            "workflow-tenant-a", "step-1", "cancelled", tenant_id="tenant-b"
        )

    unchanged = store.get("workflow-tenant-a", tenant_id="tenant-a")
    assert unchanged["status"] == "queued"
    assert unchanged["steps"][0]["state"] == "ready"

    store.set_workflow(
        "workflow-tenant-a", "running", tenant_id="tenant-a"
    )
    store.set_step(
        "workflow-tenant-a", "step-1", "running", tenant_id="tenant-a"
    )
    updated = store.get("workflow-tenant-a", tenant_id="tenant-a")
    assert updated["status"] == "running"
    assert updated["steps"][0]["state"] == "running"


def test_omega_context_agent_reviews_are_tenant_isolated(tmp_path):
    from worldcore.omega_context import OmegaContextStore

    store = OmegaContextStore(tmp_path / "omega-context-reviews.sqlite3")
    store.record_agent_review(
        "shared-task-id", "agent-1", "accepted",
        reviewer="user-a", tenant_id="tenant-a",
    )
    store.record_agent_review(
        "shared-task-id", "agent-1", "rejected",
        reviewer="user-b", tenant_id="tenant-b",
    )

    tenant_a = store.list_agent_reviews("shared-task-id", tenant_id="tenant-a")
    tenant_b = store.list_agent_reviews("shared-task-id", tenant_id="tenant-b")
    assert len(tenant_a) == 1
    assert tenant_a[0]["reviewer"] == "user-a"
    assert tenant_a[0]["tenant_id"] == "tenant-a"
    assert len(tenant_b) == 1
    assert tenant_b[0]["reviewer"] == "user-b"
    assert tenant_b[0]["tenant_id"] == "tenant-b"
    assert store.list_agent_reviews("shared-task-id", tenant_id="tenant-c") == []


def test_omega_context_review_migration_keeps_legacy_records_in_system_tenant(tmp_path):
    import sqlite3
    from worldcore.omega_context import OmegaContextStore

    database = tmp_path / "omega-context-legacy.sqlite3"
    with sqlite3.connect(database) as db:
        db.execute(
            """CREATE TABLE omega_agent_reviews (
                review_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                outcome TEXT NOT NULL CHECK(outcome IN ('accepted','rejected','needs_revision','pending')),
                findings TEXT NOT NULL,
                evidence TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                created_at TEXT NOT NULL
            )"""
        )
        db.execute(
            "INSERT INTO omega_agent_reviews VALUES (?,?,?,?,?,?,?,?)",
            ("legacy-review", "legacy-task", "agent-1", "accepted",
             "legacy", "[]", "legacy-reviewer", "2026-01-01T00:00:00+00:00"),
        )

    store = OmegaContextStore(database)
    assert store.list_agent_reviews("legacy-task", tenant_id="system")[0]["review_id"] == "legacy-review"
    assert store.list_agent_reviews("legacy-task", tenant_id="tenant-a") == []


def test_omega_context_decisions_and_generated_conflicts_are_tenant_isolated(tmp_path):
    from worldcore.omega_context import OmegaContextStore

    store = OmegaContextStore(tmp_path / "tenant-decisions.sqlite3")
    store.record_decision(
        "deployment", "blue", actor="user-a", tenant_id="tenant-a"
    )
    store.record_decision(
        "deployment", "green", actor="user-b", tenant_id="tenant-b"
    )
    store.record_decision(
        "deployment", "red", actor="user-a", tenant_id="tenant-a"
    )

    tenant_a = store.list_decisions("deployment", tenant_id="tenant-a")
    tenant_b = store.list_decisions("deployment", tenant_id="tenant-b")
    assert [row["decision"] for row in tenant_a] == ["red", "blue"]
    assert [row["decision"] for row in tenant_b] == ["green"]
    conflicts_a = store.list_conflicts(tenant_id="tenant-a")
    assert len(conflicts_a) == 1
    assert conflicts_a[0]["tenant_id"] == "tenant-a"
    assert store.list_conflicts(tenant_id="tenant-b") == []


def test_omega_context_module_relations_are_unique_per_tenant(tmp_path):
    from worldcore.omega_context import OmegaContextStore

    store = OmegaContextStore(tmp_path / "tenant-relations.sqlite3")
    relation_a = store.link_modules(
        "module-a", "module-b", "depends_on", tenant_id="tenant-a"
    )
    relation_b = store.link_modules(
        "module-a", "module-b", "depends_on", tenant_id="tenant-b"
    )

    assert relation_a["tenant_id"] == "tenant-a"
    assert relation_b["tenant_id"] == "tenant-b"
    assert relation_a["relation_id"] != relation_b["relation_id"]
    assert len(store.list_module_relations(tenant_id="tenant-a")) == 1
    assert len(store.list_module_relations(tenant_id="tenant-b")) == 1
    assert store.list_module_relations(tenant_id="tenant-c") == []


def test_omega_context_conflict_resolution_is_tenant_scoped(tmp_path):
    from worldcore.omega_context import OmegaContextStore

    store = OmegaContextStore(tmp_path / "tenant-conflicts.sqlite3")
    conflict = store.create_conflict(
        "subject", "description", tenant_id="tenant-a"
    )
    try:
        store.resolve_conflict(
            conflict["conflict_id"], "unauthorized", tenant_id="tenant-b"
        )
    except KeyError:
        pass
    else:
        raise AssertionError("A different tenant must not resolve this conflict")

    resolved = store.resolve_conflict(
        conflict["conflict_id"], "approved", tenant_id="tenant-a"
    )
    assert resolved["status"] == "resolved"
    assert resolved["tenant_id"] == "tenant-a"


def test_omega_context_legacy_shared_tables_migrate_to_system_tenant(tmp_path):
    import sqlite3
    from worldcore.omega_context import OmegaContextStore

    database = tmp_path / "legacy-context.sqlite3"
    with sqlite3.connect(database) as db:
        db.executescript(
            """
            CREATE TABLE omega_context_decisions (
                decision_id TEXT PRIMARY KEY, subject TEXT NOT NULL,
                decision TEXT NOT NULL, rationale TEXT NOT NULL,
                evidence TEXT NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE omega_module_relations (
                relation_id TEXT PRIMARY KEY, source_module TEXT NOT NULL,
                target_module TEXT NOT NULL, relation TEXT NOT NULL,
                rationale TEXT NOT NULL, created_at TEXT NOT NULL,
                UNIQUE(source_module,target_module,relation)
            );
            CREATE TABLE omega_context_conflicts (
                conflict_id TEXT PRIMARY KEY, subject TEXT NOT NULL,
                description TEXT NOT NULL, severity TEXT NOT NULL,
                source_type TEXT NOT NULL, source_id TEXT NOT NULL,
                status TEXT NOT NULL, resolution TEXT, created_at TEXT NOT NULL,
                resolved_at TEXT
            );
            INSERT INTO omega_context_decisions VALUES
                ('legacy-d','subject','old','legacy','[]','legacy-user','2026-01-01');
            INSERT INTO omega_module_relations VALUES
                ('legacy-r','module-a','module-b','depends_on','legacy','2026-01-01');
            INSERT INTO omega_context_conflicts VALUES
                ('legacy-c','subject','legacy conflict','high','manual','legacy',
                 'open',NULL,'2026-01-01',NULL);
            """
        )

    store = OmegaContextStore(database)
    assert store.list_decisions(tenant_id="system")[0]["decision_id"] == "legacy-d"
    assert store.list_decisions(tenant_id="tenant-a") == []
    assert store.list_module_relations(tenant_id="system")[0]["relation_id"] == "legacy-r"
    assert store.list_module_relations(tenant_id="tenant-a") == []
    assert store.list_conflicts(tenant_id="system")[0]["conflict_id"] == "legacy-c"
    assert store.list_conflicts(tenant_id="tenant-a") == []
    store.link_modules("module-a", "module-b", "depends_on", tenant_id="tenant-a")
    assert len(store.list_module_relations(tenant_id="tenant-a")) == 1
