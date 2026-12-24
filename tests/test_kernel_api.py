from fastapi.testclient import TestClient

from worldcore.app import app

module_registry = app.state.module_registry

client = TestClient(app)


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
                    "dependency_constraints": {},
                }
            ]
        }
    finally:
        module_registry.disable("sample-api-test")


def test_kernel_management_api_persists_modules_and_capabilities(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-api.sqlite3"))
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

    local_client = TestClient(create_app(tmp_path / "kernel-deps.sqlite3"))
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
    first = TestClient(create_app(database))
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
    client = TestClient(create_app(database))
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


def test_kernel_module_api_persists_dependency_version_constraints(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "kernel-version-constraints.sqlite3"))
    base = client.post(
        "/kernel/modules",
        json={"module_id": "versioned-base", "version": "1.4.2"},
    )
    child = client.post(
        "/kernel/modules",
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
    assert client.post("/kernel/modules/versioned-base/enable").status_code == 200
    assert client.post("/kernel/modules/versioned-child/enable").status_code == 200


def test_kernel_module_api_rejects_incompatible_dependency_version(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "kernel-version-mismatch.sqlite3"))
    client.post("/kernel/modules", json={"module_id": "versioned-base", "version": "2.0.0"})
    client.post(
        "/kernel/modules",
        json={
            "module_id": "versioned-child",
            "version": "1.0.0",
            "dependencies": ["versioned-base"],
            "dependency_constraints": {"versioned-base": "^1.0.0"},
        },
    )
    assert client.post("/kernel/modules/versioned-base/enable").status_code == 200
    response = client.post("/kernel/modules/versioned-child/enable")
    assert response.status_code == 409



def test_kernel_status_reports_fail_closed_execution_and_worker_capacity(tmp_path):
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-status.sqlite3"))
    response = local_client.get("/kernel/status")
    assert response.status_code == 200
    body = response.json()
    assert body["execution"] == "disabled-fail-closed"
    assert body["execution_recovery_enabled"] is False
    assert body["worker_pool"]["bounded"] is True
    assert body["worker_pool"]["max_workers"] > 0


def test_kernel_self_doctor_api_returns_read_only_prioritized_report(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", raising=False)
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-self-doctor-api.sqlite3"))
    response = local_client.get("/kernel/self-doctor")
    assert response.status_code == 200
    body = response.json()
    assert body["diagnostic_mode"] == "read_only"
    assert body["healthy"] is True
    assert body["finding_count"] == len(body["findings"])
    execution = next(item for item in body["findings"] if item["component"] == "execution")
    assert execution["severity"] == "info"


def test_kernel_repair_operation_catalogue_is_empty_until_handlers_are_reviewed(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-repair-catalogue.sqlite3"))
    response = local_client.get("/kernel/repairs/operations")
    assert response.status_code == 200
    assert response.json() == {"operations": []}


def test_kernel_repair_plan_api_requires_platform_operator_authentication(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-repair-auth.sqlite3"))
    response = local_client.post(
        "/kernel/repairs/plans",
        json={
            "proposals": [{
                "finding_id": "finding-1",
                "operation": "repair.example",
                "description": "Reviewed repair",
                "risk": "low",
                "reversible": True,
                "parameters": {},
            }]
        },
    )
    assert response.status_code == 401
