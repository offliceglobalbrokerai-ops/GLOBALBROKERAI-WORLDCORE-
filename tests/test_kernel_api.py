"""Kernel API authorization and persistence regressions."""
import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app


def _operator_client(tmp_path, monkeypatch, database_name="kernel-api.sqlite3"):
    client = TestClient(create_app(tmp_path / database_name))
    client.post(
        "/auth/register",
        json={
            "email": "kernel-operator@example.com",
            "display_name": "Kernel Operator",
            "password": "a-long-secure-password",
        },
    )
    login = client.post(
        "/auth/login",
        json={
            "email": "kernel-operator@example.com",
            "password": "a-long-secure-password",
        },
    )
    assert login.status_code == 200
    user_id = login.json()["user"]["user_id"]
    monkeypatch.setenv("WORLDCORE_KERNEL_ADMINS", user_id)
    return client, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_kernel_admin_api_requires_authenticated_allowlisted_operator(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    assert client.get("/kernel/modules").status_code == 401
    assert client.get("/kernel/modules", headers={"Authorization": "Bearer invalid"}).status_code == 401
    monkeypatch.setenv("WORLDCORE_KERNEL_ADMINS", "different-user-id")
    assert client.get("/kernel/modules", headers=headers).status_code == 403


def test_kernel_module_listing_is_available_to_kernel_operator(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    response = client.get("/kernel/modules", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"modules": []}


def test_kernel_management_api_persists_modules_and_capabilities(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    registered = client.post(
        "/kernel/modules",
        headers=headers,
        json={"module_id": "api-core", "version": "1.0.0", "dependencies": []},
    )
    assert registered.status_code == 201
    assert registered.json()["state"] == "registered"

    enabled = client.post("/kernel/modules/api-core/enable", headers=headers)
    assert enabled.status_code == 200
    assert enabled.json()["state"] == "enabled"

    granted = client.post(
        "/kernel/modules/api-core/capabilities/grant",
        headers=headers,
        json={"capability": "storage.read"},
    )
    assert granted.status_code == 200
    assert granted.json()["granted"] is True

    listed = client.get("/kernel/capabilities?module_id=api-core", headers=headers)
    assert listed.json()["grants"] == {"api-core": ["storage.read"]}


def test_kernel_management_api_rejects_dependency_order_violations(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    client.post("/kernel/modules", headers=headers, json={"module_id": "api-base", "version": "1.0.0"})
    client.post(
        "/kernel/modules",
        headers=headers,
        json={"module_id": "api-child", "version": "1.0.0", "dependencies": ["api-base"]},
    )
    response = client.post("/kernel/modules/api-child/enable", headers=headers)
    assert response.status_code == 409


def test_plugin_manifest_and_permissions_survive_app_restart(tmp_path, monkeypatch):
    database = tmp_path / "plugin-restart.sqlite3"
    first, headers = _operator_client(tmp_path, monkeypatch, "plugin-restart.sqlite3")
    created = first.post(
        "/plugins",
        json={
            "plugin_id": "persisted-plugin",
            "version": "1.2.3",
            "description": "persisted metadata",
            "permissions": ["storage.read"],
        },
    )
    assert created.status_code == 201
    assert first.post("/plugins/persisted-plugin/enable").status_code == 200
    assert first.post(
        "/plugins/persisted-plugin/permissions/grant",
        json={"permission": "storage.read"},
    ).status_code == 200

    second = TestClient(create_app(database))
    restored = second.get("/plugins")
    assert restored.status_code == 200
    assert restored.json()["plugins"][0]["plugin_id"] == "persisted-plugin"


def test_plugin_uninstall_removes_manifest_registry_and_grants(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch, "plugin-remove.sqlite3")
    created = client.post(
        "/plugins",
        json={
            "plugin_id": "removable-plugin",
            "version": "1.0.0",
            "permissions": ["storage.read"],
        },
    )
    assert created.status_code == 201
    assert client.post("/plugins/removable-plugin/enable").status_code == 200
    assert client.post(
        "/plugins/removable-plugin/permissions/grant",
        json={"permission": "storage.read"},
    ).status_code == 200
    assert client.post("/plugins/removable-plugin/disable").status_code == 200

    removed = client.delete("/plugins/removable-plugin")
    assert removed.status_code == 200
    assert client.get("/plugins").json()["plugins"] == []
    assert client.get("/kernel/modules", headers=headers).json()["modules"] == []
    assert client.get("/kernel/capabilities", headers=headers).json()["grants"] == {}


def test_kernel_module_api_persists_dependency_version_constraints(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    base = client.post(
        "/kernel/modules",
        headers=headers,
        json={"module_id": "versioned-base", "version": "1.4.2"},
    )
    child = client.post(
        "/kernel/modules",
        headers=headers,
        json={
            "module_id": "versioned-child",
            "version": "1.0.0",
            "dependencies": ["versioned-base"],
            "dependency_constraints": {"versioned-base": "^1.2.0"},
        },
    )
    assert base.status_code == 201
    assert child.status_code == 201
    assert child.json()["dependency_constraints"] == {"versioned-base": "^1.2.0"}
    assert client.post("/kernel/modules/versioned-base/enable", headers=headers).status_code == 200
    assert client.post("/kernel/modules/versioned-child/enable", headers=headers).status_code == 200


def test_kernel_module_api_rejects_incompatible_dependency_version(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    client.post("/kernel/modules", headers=headers, json={"module_id": "versioned-base", "version": "2.0.0"})
    client.post(
        "/kernel/modules",
        headers=headers,
        json={
            "module_id": "versioned-child",
            "version": "1.0.0",
            "dependencies": ["versioned-base"],
            "dependency_constraints": {"versioned-base": "^1.0.0"},
        },
    )
    assert client.post("/kernel/modules/versioned-base/enable", headers=headers).status_code == 200
    response = client.post("/kernel/modules/versioned-child/enable", headers=headers)
    assert response.status_code == 409


def test_kernel_status_reports_fail_closed_execution_and_worker_capacity(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    response = client.get("/kernel/status", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["execution"] == "disabled-fail-closed"
    assert body["execution_recovery_enabled"] is False
    assert body["worker_pool"]["bounded"] is True
    assert body["worker_pool"]["max_workers"] > 0

def test_kernel_admin_mutations_are_attributed_in_audit_log(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    response = client.post(
        "/kernel/modules",
        headers=headers,
        json={"module_id": "audited-module", "version": "1.0.0"},
    )
    assert response.status_code == 201
    audit = client.get("/kernel/audit", headers=headers)
    assert audit.status_code == 200
    assert any(
        item["action"] == "kernel.module.registered"
        and item["actor_id"] == client.get("/auth/me", headers=headers).json()["user_id"]
        for item in audit.json()["entries"]
    )

def test_kernel_configuration_api_is_operator_only_and_rejects_secret_values(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    assert client.get("/kernel/config").status_code == 401
    saved = client.put(
        "/kernel/config/runtime.log_level",
        headers=headers,
        json={"value": {"level": "info", "structured": True}},
    )
    assert saved.status_code == 200
    assert saved.json()["value"] == {"level": "info", "structured": True}

    rejected = client.put(
        "/kernel/config/runtime.connection",
        headers=headers,
        json={"value": {"api_token": "must-not-be-stored"}},
    )
    assert rejected.status_code == 422

    listed = client.get("/kernel/config", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()["settings"]) == 1
    deleted = client.delete("/kernel/config/runtime.log_level", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

def test_kernel_config_mutation_and_audit_are_atomic(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch, "kernel-config-atomic.sqlite3")
    kernel = client.app.state.kernel
    saved = client.put(
        "/kernel/config/runtime.mode", headers=headers, json={"value": "safe"}
    )
    assert saved.status_code == 200
    audit_before = client.get("/kernel/audit", headers=headers).json()["entries"]
    original_append = kernel.store._append_event_transaction

    def fail_audit(connection, event_id, event_name, payload, occurred_at, actor_id="system"):
        if event_name.startswith("kernel.admin.config."):
            raise OSError("audit database unavailable")
        return original_append(connection, event_id, event_name, payload, occurred_at, actor_id)

    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_audit)
    with pytest.raises(OSError, match="audit database unavailable"):
        client.put(
            "/kernel/config/runtime.mode", headers=headers, json={"value": "unsafe"}
        )
    assert client.get(
        "/kernel/config/runtime.mode", headers=headers
    ).json()["value"] == "safe"
    assert client.get("/kernel/audit", headers=headers).json()["entries"] == audit_before

    monkeypatch.setattr(kernel.store, "_append_event_transaction", original_append)
    updated = client.put(
        "/kernel/config/runtime.mode", headers=headers, json={"value": "delete-me"}
    )
    assert updated.status_code == 200
    audit_before_delete = client.get("/kernel/audit", headers=headers).json()["entries"]
    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_audit)
    with pytest.raises(OSError, match="audit database unavailable"):
        client.delete("/kernel/config/runtime.mode", headers=headers)
    assert client.get("/kernel/config/runtime.mode", headers=headers).json()["value"] == "delete-me"
    assert client.get("/kernel/audit", headers=headers).json()["entries"] == audit_before_delete

def test_kernel_module_registration_rolls_back_when_audit_fails(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch, "kernel-module-atomic.sqlite3")
    kernel = client.app.state.kernel
    original_append = kernel.store._append_event_transaction

    def fail_module_audit(connection, event_id, event_name, payload, occurred_at, actor_id="system"):
        if event_name == "kernel.module.registered":
            raise OSError("module audit unavailable")
        return original_append(connection, event_id, event_name, payload, occurred_at, actor_id)

    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_module_audit)
    with pytest.raises(OSError, match="module audit unavailable"):
        client.post(
            "/kernel/modules", headers=headers,
            json={"module_id": "must-rollback", "version": "1.0.0"},
        )
    assert all(item.module_id != "must-rollback" for item in kernel.list_modules())
    assert not any(
        item["action"] == "kernel.module.registered"
        and item["payload"].get("module_id") == "must-rollback"
        for item in kernel.list_audit()
    )




def test_kernel_shutdown_closes_worker_pool_supervisor_and_store(tmp_path, monkeypatch):
    app = create_app(tmp_path / "kernel-shutdown.sqlite3")
    with TestClient(app):
        kernel = app.state.kernel
        pool = app.state.kernel_worker_pool
        supervisor = app.state.execution_supervisor
        assert kernel._closed is False
        assert pool.snapshot()["closed"] is False
        assert supervisor._unsubscribe_events

    assert kernel._closed is True
    assert pool.snapshot()["closed"] is True
    assert supervisor._unsubscribe_events == []
    with pytest.raises(RuntimeError, match="closed"):
        kernel.list_modules()


def test_kernel_status_includes_live_database_and_audit_integrity(tmp_path, monkeypatch):
    client, headers = _operator_client(tmp_path, monkeypatch)
    response = client.get("/kernel/status", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["health"]["ok"] is True
    assert body["database_integrity"]["ok"] is True
    assert body["audit_integrity"]["ok"] is True
    assert body["worker_pool"]["bounded"] is True
