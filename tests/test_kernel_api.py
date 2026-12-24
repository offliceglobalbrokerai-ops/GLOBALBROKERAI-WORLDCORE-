from uuid import uuid4

from fastapi.testclient import TestClient

from worldcore.app import app

module_registry = app.state.module_registry

client = TestClient(app)


def kernel_admin_headers(test_client):
    suffix = uuid4().hex
    email = f"kernel-admin-{suffix}@example.com"
    password = "kernel-test-password-2026"
    created = test_client.post("/auth/register", json={
        "email": email,
        "display_name": "Kernel Test Admin",
        "password": password,
    })
    assert created.status_code == 201
    user_id = created.json()["user_id"]
    login = test_client.post("/auth/login", json={
        "email": email,
        "password": password,
    })
    assert login.status_code == 200
    test_client.app.state.jurisdiction_access.seed_from_environment(admins=user_id)
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_kernel_module_listing_is_empty_by_default() -> None:
    headers = kernel_admin_headers(client)
    response = client.get("/kernel/modules", headers=headers)
    assert response.status_code == 200
    assert response.json() == {"modules": []}


def test_kernel_module_listing_reports_registered_modules() -> None:
    headers = kernel_admin_headers(client)

    class SampleModule:
        module_id = "sample-api-test"
        version = "1.0.0"

    module_registry.register(SampleModule())
    try:
        response = client.get("/kernel/modules", headers=headers)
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
    headers = kernel_admin_headers(local_client)
    registered = local_client.post(
        "/kernel/modules",
        json={"module_id": "api-core", "version": "1.0.0", "dependencies": []},
        headers=headers,
    )
    assert registered.status_code == 201
    assert registered.json()["state"] == "registered"

    enabled = local_client.post("/kernel/modules/api-core/enable", headers=headers)
    assert enabled.status_code == 200
    assert enabled.json()["state"] == "enabled"

    granted = local_client.post(
        "/kernel/modules/api-core/capabilities/grant",
        json={"capability": "storage.read"},
        headers=headers,
    )
    assert granted.status_code == 200
    assert granted.json()["granted"] is True

    listed = local_client.get("/kernel/capabilities?module_id=api-core", headers=headers)
    assert listed.json()["grants"] == {"api-core": ["storage.read"]}


def test_kernel_management_api_rejects_dependency_order_violations(tmp_path) -> None:
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-deps.sqlite3"))
    headers = kernel_admin_headers(local_client)
    local_client.post(
        "/kernel/modules",
        json={"module_id": "api-base", "version": "1.0.0"},
        headers=headers,
    )
    local_client.post(
        "/kernel/modules",
        json={
            "module_id": "api-child",
            "version": "1.0.0",
            "dependencies": ["api-base"],
        },
        headers=headers,
    )
    response = local_client.post("/kernel/modules/api-child/enable", headers=headers)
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
    headers = kernel_admin_headers(client)
    assert client.get("/kernel/modules", headers=headers).json()["modules"] == []
    assert client.get("/kernel/capabilities", headers=headers).json()["grants"] == {}


def test_kernel_module_api_persists_dependency_version_constraints(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "kernel-version-constraints.sqlite3"))
    headers = kernel_admin_headers(client)
    base = client.post(
        "/kernel/modules",
        json={"module_id": "versioned-base", "version": "1.4.2"},
        headers=headers,
    )
    child = client.post(
        "/kernel/modules",
        json={
            "module_id": "versioned-child",
            "version": "1.0.0",
            "dependencies": ["versioned-base"],
            "dependency_constraints": {"versioned-base": "^1.2.0"},
        },
        headers=headers,
    )
    assert base.status_code == 201
    assert child.status_code == 201
    assert child.json()["dependency_constraints"] == {"versioned-base": "^1.2.0"}
    assert client.post("/kernel/modules/versioned-base/enable", headers=headers).status_code == 200
    assert client.post("/kernel/modules/versioned-child/enable", headers=headers).status_code == 200


def test_kernel_module_api_rejects_incompatible_dependency_version(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "kernel-version-mismatch.sqlite3"))
    headers = kernel_admin_headers(client)
    client.post(
        "/kernel/modules",
        json={"module_id": "versioned-base", "version": "2.0.0"},
        headers=headers,
    )
    client.post(
        "/kernel/modules",
        json={
            "module_id": "versioned-child",
            "version": "1.0.0",
            "dependencies": ["versioned-base"],
            "dependency_constraints": {"versioned-base": "^1.0.0"},
        },
        headers=headers,
    )
    assert client.post("/kernel/modules/versioned-base/enable", headers=headers).status_code == 200
    response = client.post("/kernel/modules/versioned-child/enable", headers=headers)
    assert response.status_code == 409



def test_kernel_status_reports_fail_closed_execution_and_worker_capacity(tmp_path):
    from worldcore.app import create_app

    local_client = TestClient(create_app(tmp_path / "kernel-status.sqlite3"))
    headers = kernel_admin_headers(local_client)
    response = local_client.get("/kernel/status", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["execution"] == "disabled-fail-closed"
    assert body["execution_recovery_enabled"] is False
    assert body["worker_pool"]["bounded"] is True
    assert body["worker_pool"]["max_workers"] > 0



def test_kernel_self_doctor_api_returns_read_only_diagnosis(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "kernel-self-doctor-api.sqlite3"))
    headers = kernel_admin_headers(client)
    response = client.get("/kernel/self-doctor", headers=headers)

    assert response.status_code == 200
    report = response.json()
    assert report["component"] == "kernel-self-doctor"
    assert report["read_only"] is True
    assert report["status"] in {"healthy", "advisory"}
    assert all(item["automatic_repair"] is False for item in report["findings"])



def test_kernel_control_api_requires_account_and_global_role(tmp_path, monkeypatch):
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_JURISDICTION_ADMINS", raising=False)
    client = TestClient(create_app(tmp_path / "kernel-control-auth.sqlite3"))
    assert client.get("/kernel/status").status_code == 401

    created = client.post("/auth/register", json={
        "email": "kernel-reader@example.com",
        "display_name": "Kernel Reader",
        "password": "kernel-test-password-2026",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "kernel-reader@example.com",
        "password": "kernel-test-password-2026",
    })
    reader = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/kernel/status", headers=reader).status_code == 403
    denied = client.put(
        "/kernel/config/example.setting",
        headers=reader,
        json={"value": "not-allowed"},
    )
    assert denied.status_code == 403

    admin = kernel_admin_headers(client)
    assert client.get("/kernel/status", headers=admin).status_code == 200
    updated = client.put(
        "/kernel/config/example.setting",
        headers=admin,
        json={"value": "allowed"},
    )
    assert updated.status_code == 200


def test_omniogen_license_api_installs_and_enforces_revocation(tmp_path):
    import base64
    from datetime import datetime, timedelta, timezone

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from worldcore.app import create_app
    from worldcore.kernel import KernelLicenseRevocationVerifier, KernelLicenseVerifier
    from worldcore.kernel.licensing import canonical_license_payload

    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    claims = {
        "license_id": "license-api-revoke",
        "product_id": "globalbrokerai.kernel",
        "edition": "professional",
        "issued_at": (now - timedelta(minutes=2)).isoformat(),
        "not_before": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(days=30)).isoformat(),
        "customer_id": "customer-api-test",
        "tenant_id": "tenant-api-test",
        "features": ["kernel.repair.planner"],
    }
    license_document = {
        "key_id": "api-test-key",
        "payload": claims,
        "signature": base64.b64encode(
            private.sign(canonical_license_payload(claims))
        ).decode("ascii"),
    }
    revocation_claims = {
        "product_id": "globalbrokerai.kernel",
        "sequence": 1,
        "issued_at": now.isoformat(),
        "revoked_license_ids": ["license-api-revoke"],
    }
    revocation_document = {
        "key_id": "api-test-key",
        "payload": revocation_claims,
        "signature": base64.b64encode(
            private.sign(canonical_license_payload(revocation_claims))
        ).decode("ascii"),
    }
    client = TestClient(create_app(
        tmp_path / "license-api.sqlite3",
        license_verifier=KernelLicenseVerifier({"api-test-key": public}),
        license_revocation_verifier=KernelLicenseRevocationVerifier(
            {"api-test-key": public}
        ),
    ))
    headers = kernel_admin_headers(client)

    initial = client.get("/kernel/license/status", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["configured"] is True
    assert initial.json()["installed"] is False

    installed = client.post(
        "/kernel/license/install",
        headers=headers,
        json={"document": license_document, "tenant_id": "tenant-api-test"},
    )
    assert installed.status_code == 200
    assert installed.json()["installed"] is True

    active = client.get("/kernel/license/status", headers=headers)
    assert active.json()["features"] == [
        {"feature": "kernel.repair.planner", "allowed": True, "reason": "valid"}
    ]

    revoked = client.post(
        "/kernel/license/revocations",
        headers=headers,
        json={"document": revocation_document},
    )
    assert revoked.status_code == 200
    assert revoked.json()["sequence"] == 1

    after_revocation = client.get("/kernel/license/status", headers=headers)
    assert after_revocation.json()["valid"] is False
    assert after_revocation.json()["reason"] == "license_revoked"
    assert after_revocation.json()["features"] == [
        {"feature": "kernel.repair.planner", "allowed": False, "reason": "license_revoked"}
    ]


def test_omniogen_license_status_requires_global_operator_role(tmp_path):
    from worldcore.app import create_app

    client = TestClient(create_app(tmp_path / "license-api-auth.sqlite3"))
    created = client.post("/auth/register", json={
        "email": "license-reader@example.com",
        "display_name": "License Reader",
        "password": "kernel-test-password-2026",
    })
    assert created.status_code == 201
    login = client.post("/auth/login", json={
        "email": "license-reader@example.com",
        "password": "kernel-test-password-2026",
    })
    reader = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/kernel/license/status", headers=reader).status_code == 403


def test_license_verifiers_load_only_operator_public_key_manifest(tmp_path, monkeypatch):
    import base64
    import json

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from worldcore.app import load_kernel_license_verifiers_from_environment
    from worldcore.kernel import KernelLicenseRevocationVerifier, KernelLicenseVerifier

    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    manifest = tmp_path / "trusted-public-keys.json"
    manifest.write_text(json.dumps({
        "key_id": "operator-key-1",
        "algorithm": "Ed25519",
        "public_key_base64": base64.b64encode(public).decode("ascii"),
    }), encoding="utf-8")
    monkeypatch.setenv("WORLDCORE_LICENSE_PUBLIC_KEY_MANIFEST", str(manifest))

    license_verifier, revocation_verifier = load_kernel_license_verifiers_from_environment()
    assert license_verifier is not None
    assert revocation_verifier is not None
    assert isinstance(license_verifier, KernelLicenseVerifier)
    assert isinstance(revocation_verifier, KernelLicenseRevocationVerifier)
