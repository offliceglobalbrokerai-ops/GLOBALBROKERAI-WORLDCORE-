"""Tenant-scoped plugin execution API authorization tests."""
import hashlib
import io
import json
import zipfile

from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.plugins.sandbox import PluginProcessSupervisor, SandboxResult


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


def test_plugin_execution_api_records_execution_through_kernel_supervisor(tmp_path, monkeypatch):
    class FakeSandbox:
        enabled = True

        def execute(self, **kwargs):
            return SandboxResult(
                plugin_id=kwargs["plugin_id"],
                return_code=0,
                output={"tenant_id": kwargs["payload"]["tenant_id"], "ok": True},
            )

        def cancel(self, execution_id):
            return False

    sandbox = FakeSandbox()
    monkeypatch.setattr(
        PluginProcessSupervisor,
        "from_environment",
        classmethod(lambda cls: sandbox),
    )
    app = create_app(tmp_path / "plugin-kernel-execution.sqlite3")
    client = TestClient(app)
    owner = account(client, "kernel-owner@example.com", "Kernel Owner")
    organization = client.post(
        "/organizations", headers=owner, json={"name": "Kernel Acme"},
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
    assert body["result"]["output"]["ok"] is True
    record = app.state.kernel.store.get_execution(body["execution_id"])
    assert record["tenant_id"] == organization_id
    assert record["module_id"] == "tenant-plugin.runtime"
    assert record["status"] == "succeeded"
    actor = app.state.auth_service.authenticate(owner["Authorization"].split(" ", 1)[1])
    execution_audit = [
        item for item in app.state.kernel.store.list_audit(limit=50)
        if item["event_id"] in {
            f"execution:{body['execution_id']}:started",
            f"execution:{body['execution_id']}:succeeded",
        }
    ]
    assert len(execution_audit) == 2
    assert {item["actor_id"] for item in execution_audit} == {str(actor["user_id"])}
    assert app.state.kernel.audit_integrity()["ok"] is True
