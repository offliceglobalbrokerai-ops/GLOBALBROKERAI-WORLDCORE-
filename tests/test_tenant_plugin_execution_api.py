"""Tenant-scoped plugin execution API authorization tests."""
import hashlib
import io
import json
import sys
import zipfile

from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.kernel.execution import ExecutionRequest


def account(client, email, name):
    password = "secure-password-long-123"
    client.post("/auth/register", json={
        "email": email, "display_name": name, "password": password,
    })
    login = client.post("/auth/login", json={"email": email, "password": password})
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def plugin_package():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("plugin.json", json.dumps({
            "plugin_id": "crm.connector",
            "version": "1.0.0",
            "description": "API execution test",
            "permissions": ["crm.read"],
            "entrypoint": "src/main.py",
        }))
        archive.writestr("src/main.py", "def run(payload): return payload")
    return stream.getvalue()


def install_ready_plugin(client, headers, organization_id):
    registered = client.post(
        f"/organizations/{organization_id}/plugins",
        headers=headers,
        json={
            "plugin_id": "crm.connector",
            "version": "1.0.0",
            "description": "CRM connector",
            "permissions": ["crm.read"],
        },
    )
    assert registered.status_code == 201
    granted = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/permissions/grant",
        headers=headers,
        json={"permission": "crm.read"},
    )
    assert granted.status_code == 200
    data = plugin_package()
    import base64

    installed = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/packages",
        headers=headers,
        json={
            "package_base64": base64.b64encode(data).decode("ascii"),
            "expected_sha256": hashlib.sha256(data).hexdigest(),
        },
    )
    assert installed.status_code == 201


def test_plugin_execution_api_requires_authenticated_organization_member(tmp_path):
    client = TestClient(create_app(tmp_path / "plugin-execution.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    outsider = account(client, "outsider@example.com", "Outsider")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"},
    )
    organization_id = organization.json()["organization_id"]
    install_ready_plugin(client, owner, organization_id)

    denied = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=outsider,
        json={"version": "1.0.0", "permission": "crm.read", "payload": {}},
    )
    assert denied.status_code == 403


def test_plugin_execution_api_fails_closed_without_configured_sandbox(tmp_path):
    client = TestClient(create_app(tmp_path / "plugin-execution.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"},
    )
    organization_id = organization.json()["organization_id"]
    install_ready_plugin(client, owner, organization_id)

    response = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=owner,
        json={
            "version": "1.0.0",
            "permission": "crm.read",
            "payload": {"record_id": "record-1"},
        },
    )
    assert response.status_code == 503
    assert "sandbox launcher" in response.json()["detail"]
    quota = client.app.state.kernel.resources.snapshot()["tenant_modules"]
    scope = quota[f"{organization_id}:worldcore.tenant-plugin-runtime"]
    assert scope["limits"] == {"cpu_units": 2, "memory_mb": 128}


def test_plugin_execution_api_uses_central_kernel_execution_lifecycle(tmp_path, monkeypatch):
    client = TestClient(create_app(tmp_path / "plugin-kernel-lifecycle.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"},
    )
    organization_id = organization.json()["organization_id"]
    install_ready_plugin(client, owner, organization_id)

    supervisor = client.app.state.kernel_execution_supervisor
    original_run = supervisor.run_for_actor
    captured = []

    def track_run(execution_id, execution_request, *, actor_id):
        captured.append((execution_id, execution_request, actor_id))
        return original_run(execution_id, execution_request, actor_id=actor_id)

    monkeypatch.setattr(supervisor, "run_for_actor", track_run)

    def forbidden_direct_execution(**kwargs):
        raise AssertionError("tenant runtime policy must not execute outside the kernel")

    monkeypatch.setattr(
        client.app.state.tenant_plugin_runtime_policy,
        "execute",
        forbidden_direct_execution,
    )

    response = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=owner,
        json={
            "version": "1.0.0",
            "permission": "crm.read",
            "payload": {"record_id": "record-1"},
        },
    )

    # No external launcher is configured in this test: the kernel lifecycle
    # must still own the attempt and fail closed at the gateway.
    assert response.status_code == 503
    assert len(captured) == 1
    execution_id, execution_request, actor_id = captured[0]
    assert isinstance(execution_request, ExecutionRequest)
    assert execution_request.module_id == "worldcore.tenant-plugin-runtime"
    assert execution_request.permission == "plugin.execute"
    assert execution_request.payload == {
        "tenant_plugin_permission": "crm.read",
        "input": {"record_id": "record-1"},
    }
    assert actor_id
    record = client.app.state.kernel_execution_supervisor.get(execution_id)
    assert record is not None
    assert record["tenant_id"] == organization_id
    assert record["status"] == "failed"


def test_plugin_execution_api_completes_kernel_lifecycle_and_releases_quota(
    tmp_path, monkeypatch,
):
    launcher_code = (
        "import json,sys; req=json.load(sys.stdin); "
        "payload=req['payload']; "
        "print(json.dumps({'tenant_id':payload['tenant_id'],"
        "'module_id':payload['module_id'],'input':payload['input']}))"
    )
    monkeypatch.setenv(
        "WORLDCORE_PLUGIN_SANDBOX_LAUNCHER",
        json.dumps([sys.executable, "-c", launcher_code]),
    )
    client = TestClient(create_app(tmp_path / "plugin-kernel-success.sqlite3"))
    owner = account(client, "success@example.com", "Owner")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"},
    )
    organization_id = organization.json()["organization_id"]
    install_ready_plugin(client, owner, organization_id)

    response = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=owner,
        json={
            "version": "1.0.0",
            "permission": "crm.read",
            "payload": {"record_id": "record-42"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["plugin_id"] == "crm.connector"
    assert body["return_code"] == 0
    assert body["output"] == {
        "tenant_id": organization_id,
        "module_id": "worldcore.tenant-plugin-runtime",
        "input": {"record_id": "record-42"},
    }
    record = client.app.state.kernel_execution_supervisor.get(body["execution_id"])
    assert record is not None
    assert record["tenant_id"] == organization_id
    assert record["status"] == "succeeded"
    usage = client.app.state.kernel.resources.usage(
        "worldcore.tenant-plugin-runtime", tenant_id=organization_id,
    )
    assert usage.cpu_units == 0
    assert usage.memory_mb == 0


def test_plugin_execution_api_rejects_missing_session_and_invalid_payload(tmp_path):
    client = TestClient(create_app(tmp_path / "plugin-execution.sqlite3"))
    path = "/organizations/org-a/plugins/crm.connector/execute"
    assert client.post(
        path,
        json={"version": "1.0.0", "permission": "crm.read", "payload": {}},
    ).status_code == 401
    assert client.post(
        path,
        headers={"Authorization": "Bearer invalid"},
        json={
            "version": "1.0.0",
            "permission": "crm.read",
            "payload": {},
            "package_root": "/tmp/attacker",
            "entrypoint": "evil.py",
        },
    ).status_code == 422


def test_plugin_execution_api_rejects_viewer_role(tmp_path):
    client = TestClient(create_app(tmp_path / "plugin-viewer.sqlite3"))
    owner = account(client, "owner@example.com", "Owner")
    viewer = account(client, "viewer@example.com", "Viewer")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Acme"},
    )
    organization_id = organization.json()["organization_id"]
    invite = client.post(
        f"/organizations/{organization_id}/invitations",
        headers=owner,
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert invite.status_code == 201
    accepted = client.post(
        "/organizations/invitations/accept",
        headers=viewer,
        json={"token": invite.json()["invitation_token"]},
    )
    assert accepted.status_code == 200
    install_ready_plugin(client, owner, organization_id)

    response = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=viewer,
        json={"version": "1.0.0", "permission": "crm.read", "payload": {}},
    )
    assert response.status_code == 403
