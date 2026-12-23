import os

from fastapi.testclient import TestClient
import pytest

from worldcore.app import create_app


def _create_authenticated_test_app():
    previous_admin = os.environ.get("WORLDCORE_API_TOKEN")
    previous_read = os.environ.get("WORLDCORE_READ_TOKEN")
    os.environ["WORLDCORE_API_TOKEN"] = "test-kernel-admin-token"
    os.environ.pop("WORLDCORE_READ_TOKEN", None)
    try:
        return create_app(":memory:")
    finally:
        if previous_admin is None:
            os.environ.pop("WORLDCORE_API_TOKEN", None)
        else:
            os.environ["WORLDCORE_API_TOKEN"] = previous_admin
        if previous_read is None:
            os.environ.pop("WORLDCORE_READ_TOKEN", None)
        else:
            os.environ["WORLDCORE_READ_TOKEN"] = previous_read


app = _create_authenticated_test_app()


@pytest.fixture(autouse=True)
def configure_kernel_admin_token(monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "test-kernel-admin-token")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)


module_registry = app.state.module_registry

client = TestClient(
    app,
    headers={"Authorization": "Bearer test-kernel-admin-token"},
)


def test_kernel_module_listing_is_empty_by_default() -> None:
    response = client.get("/kernel/modules")
    assert response.status_code == 200
    assert response.json() == {"modules": []}


def test_kernel_module_listing_reports_registered_modules() -> None:
    class SampleModule:
        module_id = "sample-api-test"
        version = "1.0.0"

    module_registry.register(SampleModule())
    try:
        response = client.get("/kernel/modules")
        assert response.status_code == 200
        assert response.json() == {
            "modules": [
                {
                    "module_id": "sample-api-test",
                    "version": "1.0.0",
                    "state": "registered",
                    "dependencies": [],
                }
            ]
        }
    finally:
        module_registry.disable("sample-api-test")


def test_kernel_management_api_persists_modules_and_capabilities(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(
        create_app(tmp_path / "kernel-api.sqlite3"),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
    registered = local_client.post(
        "/kernel/modules",
        json={"module_id": "api-core", "version": "1.0.0", "dependencies": []},
    )
    assert registered.status_code == 201
    assert registered.json()["state"] == "registered"

    enabled = local_client.post("/kernel/modules/api-core/enable")
    assert enabled.status_code == 200
    assert enabled.json()["state"] == "enabled"

    granted = local_client.post(
        "/kernel/modules/api-core/capabilities/grant",
        json={"capability": "storage.read"},
    )
    assert granted.status_code == 200
    assert granted.json()["granted"] is True

    listed = local_client.get("/kernel/capabilities?module_id=api-core")
    assert listed.json()["grants"] == {"api-core": ["storage.read"]}


def test_kernel_management_api_rejects_dependency_order_violations(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(
        create_app(tmp_path / "kernel-deps.sqlite3"),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
    local_client.post("/kernel/modules", json={"module_id": "api-base", "version": "1.0.0"})
    local_client.post(
        "/kernel/modules",
        json={
            "module_id": "api-child",
            "version": "1.0.0",
            "dependencies": ["api-base"],
        },
    )
    response = local_client.post("/kernel/modules/api-child/enable")
    assert response.status_code == 409


def test_plugin_manifest_and_permissions_survive_app_restart(tmp_path) -> None:
    from worldcore.app import create_app

    database = tmp_path / "plugin-restart.sqlite3"
    first = TestClient(
        create_app(database),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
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

    second = TestClient(
        create_app(database),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
    restored = second.get("/plugins")
    assert restored.status_code == 200
    assert restored.json()["plugins"] == [
        {
            "plugin_id": "persisted-plugin",
            "version": "1.2.3",
            "description": "persisted metadata",
            "permissions": ["storage.read"],
            "granted_permissions": ["storage.read"],
            "state": "enabled",
        }
    ]


def test_plugin_uninstall_removes_manifest_registry_and_grants(tmp_path) -> None:
    from worldcore.app import create_app

    database = tmp_path / "plugin-remove.sqlite3"
    client = TestClient(
        create_app(database),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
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
    assert client.get("/kernel/modules").json()["modules"] == []
    assert client.get("/kernel/capabilities").json()["grants"] == {}



def test_kernel_mutations_fail_closed_when_admin_token_is_not_configured(
    tmp_path, monkeypatch
):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    local_client = TestClient(create_app(tmp_path / "kernel-no-admin.sqlite3"))

    # Read-only inspection remains available; state changes are disabled.
    assert local_client.get("/kernel/modules").status_code == 200
    response = local_client.post(
        "/kernel/modules",
        json={"module_id": "blocked-module", "version": "1.0.0"},
    )
    assert response.status_code == 503
    assert "WORLDCORE_API_TOKEN" in response.json()["detail"]


def test_kernel_mutations_require_admin_token_even_with_read_token(
    tmp_path, monkeypatch
):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "read-secret")
    local_client = TestClient(create_app(tmp_path / "kernel-read-only.sqlite3"))

    response = local_client.post(
        "/kernel/modules",
        headers={"Authorization": "Bearer read-secret"},
        json={"module_id": "blocked-module", "version": "1.0.0"},
    )
    assert response.status_code == 403


def test_kernel_mutations_accept_configured_admin_token_only(
    tmp_path, monkeypatch
):
    from worldcore.app import create_app

    monkeypatch.setenv("WORLDCORE_API_TOKEN", "admin-secret")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    local_client = TestClient(create_app(tmp_path / "kernel-admin-token.sqlite3"))

    payload = {"module_id": "admin-module", "version": "1.0.0"}
    assert local_client.post("/kernel/modules", json=payload).status_code == 401
    allowed = local_client.post(
        "/kernel/modules",
        headers={"Authorization": "Bearer admin-secret"},
        json=payload,
    )
    assert allowed.status_code == 201



def test_omega_mutations_fail_closed_without_admin_token(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    local_client = TestClient(create_app(tmp_path / "omega-no-admin.sqlite3"))

    response = local_client.post("/omega/modules/missing-module/enable")
    assert response.status_code == 503


def test_omega_mutations_reject_read_only_token(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "read-secret")
    local_client = TestClient(create_app(tmp_path / "omega-read-only.sqlite3"))

    response = local_client.post(
        "/omega/modules/missing-module/enable",
        headers={"Authorization": "Bearer read-secret"},
    )
    assert response.status_code == 403



def test_plugin_registry_mutations_fail_closed_without_admin_token(
    tmp_path, monkeypatch
):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    local_client = TestClient(create_app(tmp_path / "plugins-no-admin.sqlite3"))

    response = local_client.post(
        "/plugins",
        json={
            "plugin_id": "blocked-plugin",
            "version": "1.0.0",
            "permissions": ["storage.read"],
        },
    )
    assert response.status_code == 503


def test_task_endpoints_fail_closed_without_admin_token(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    local_client = TestClient(create_app(tmp_path / "tasks-no-admin.sqlite3"))

    assert local_client.get("/tasks").status_code == 503
    assert local_client.get("/tasks/example-task").status_code == 503
    assert local_client.post(
        "/tasks",
        json={"prompt": "private task", "provider": "local", "model": "test"},
    ).status_code == 503


def test_task_endpoints_reject_read_only_token(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.setenv("WORLDCORE_READ_TOKEN", "read-secret")
    local_client = TestClient(create_app(tmp_path / "tasks-read-only.sqlite3"))
    headers = {"Authorization": "Bearer read-secret"}

    assert local_client.get("/tasks", headers=headers).status_code == 403
    assert local_client.get("/tasks/example-task", headers=headers).status_code == 403
    assert local_client.post(
        "/tasks",
        headers=headers,
        json={"prompt": "private task", "provider": "local", "model": "test"},
    ).status_code == 403


def test_kernel_status_reflects_degraded_health(tmp_path, monkeypatch):
    from worldcore.app import create_app

    local_app = create_app(tmp_path / "kernel-status-health.sqlite3")
    local_client = TestClient(
        local_app,
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
    degraded = {
        "status": "degraded",
        "ok": False,
        "checks": {"audit_chain": {"ok": False, "reason": "test"}},
    }
    monkeypatch.setattr(local_app.state.kernel.health, "report", lambda: degraded)

    response = local_client.get("/kernel/status")

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert response.json()["health"] == degraded


def test_kernel_status_separates_control_plane_from_production_readiness(tmp_path):
    from worldcore.app import create_app

    local_client = TestClient(
        create_app(tmp_path / "kernel-production-readiness.sqlite3"),
        headers={"Authorization": "Bearer test-kernel-admin-token"},
    )
    response = local_client.get("/kernel/status")

    assert response.status_code == 200
    payload = response.json()
    # The local metadata/control plane can be healthy while untrusted plugin
    # execution remains disabled and production security is not certified.
    assert payload["status"] in {"ready", "degraded"}
    assert payload["production_status"] == "not_ready"
    assert payload["production_ready"] is False
    assert "host_os_sandbox" in payload["production_blockers"]
    assert payload["health"]["checks"]["execution"]["execution_enabled"] is False
