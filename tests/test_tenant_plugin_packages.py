import hashlib
import io
import json
import zipfile

import pytest

from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.tenant_store import TenantPluginStore


def package(plugin_id, version, permissions, entrypoint=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("plugin.json", json.dumps({
            "plugin_id": plugin_id, "version": version,
            "description": "test package", "permissions": permissions, "entrypoint": entrypoint,
        }))
        archive.writestr("README.md", "metadata-only package")
    return stream.getvalue()


def setup_manager(tmp_path):
    db = tmp_path / "worldcore.sqlite"
    metadata = TenantPluginStore(db)
    manager = TenantPluginPackageManager(db, metadata)
    return metadata, manager


def test_tenant_package_install_and_health_are_scoped(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    metadata.register("org-b", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-b")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    digest = hashlib.sha256(data).hexdigest()
    result = manager.install("org-a", "crm.connector", data, digest, "user-a")
    assert result["executed"] is False
    assert result["status"] == "installed_metadata_only"
    assert manager.health("org-a", "crm.connector", "1.0.0")["healthy"] is True
    assert manager.list_versions("org-b", "crm.connector") == []
    with pytest.raises(KeyError):
        manager.health("org-b", "crm.connector", "1.0.0")


def test_tenant_package_requires_matching_manifest_and_digest(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    wrong = package("other.plugin", "1.0.0", ["crm.read"])
    with pytest.raises(ValueError):
        manager.install("org-a", "crm.connector", wrong, hashlib.sha256(wrong).hexdigest(), "user-a")
    valid = package("crm.connector", "1.0.0", ["crm.read"])
    with pytest.raises(ValueError):
        manager.install("org-a", "crm.connector", valid, "0" * 64, "user-a")


def test_tenant_package_uninstall_cannot_cross_tenant(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    with pytest.raises(KeyError):
        manager.uninstall("org-b", "crm.connector", "1.0.0", "user-b")
    assert manager.uninstall("org-a", "crm.connector", "1.0.0", "user-a") is True



def test_duplicate_package_install_does_not_leave_orphaned_directory(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    digest = hashlib.sha256(data).hexdigest()
    manager.install("org-a", "crm.connector", data, digest, "user-a")
    with pytest.raises(Exception):
        manager.install("org-a", "crm.connector", data, digest, "user-a")
    assert len(manager.list_versions("org-a", "crm.connector")) == 1
    assert manager.health("org-a", "crm.connector", "1.0.0")["healthy"] is True


def test_execution_info_requires_declared_entrypoint_and_stays_inside_tenant(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"], "src/main.py")
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    info = manager.execution_info("org-a", "crm.connector", "1.0.0")
    assert info["entrypoint"] == "src/main.py"
    assert (tmp_path / "tenant_plugin_packages").resolve() in __import__("pathlib").Path(info["package_root"]).resolve().parents
    with pytest.raises(KeyError):
        manager.execution_info("org-b", "crm.connector", "1.0.0")


def test_execution_info_fails_closed_when_manifest_has_no_entrypoint(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    with pytest.raises(ValueError, match="no declared entrypoint"):
        manager.execution_info("org-a", "crm.connector", "1.0.0")


def test_tenant_plugin_execution_requires_contract_and_uses_configured_supervisor(tmp_path, monkeypatch):
    import base64
    import sys
    from datetime import datetime, timedelta, timezone
    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    launcher = [
        sys.executable, "-c",
        "import json,sys; req=json.load(sys.stdin); "
        "print(json.dumps({'accepted':True,'plugin':req['plugin_id']}))",
    ]
    monkeypatch.setenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", json.dumps(launcher))
    database = tmp_path / "tenant-execution.sqlite3"
    app = create_app(database)
    client = TestClient(app)
    user = app.state.auth_service.register(
        email="plugin-owner@example.com", display_name="Owner",
        password="a-long-secure-password",
    )
    logged = app.state.auth_service.login(
        email="plugin-owner@example.com", password="a-long-secure-password",
    )
    assert logged is not None
    token = logged[1]
    headers = {"Authorization": f"Bearer {token}"}
    organization = app.state.organization_access.create("Plugin Org", user["user_id"])
    organization_id = organization["organization_id"]

    registered = client.post(
        f"/organizations/{organization_id}/plugins",
        headers=headers,
        json={"plugin_id":"crm.connector","version":"1.0.0","permissions":["crm.read"]},
    )
    assert registered.status_code == 201, registered.text
    granted = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/permissions/grant",
        headers=headers, json={"permission":"crm.read"},
    )
    assert granted.status_code == 200, granted.text

    data = package("crm.connector", "1.0.0", ["crm.read"], "src/main.py")
    installed = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/packages",
        headers=headers,
        json={"package_base64":base64.b64encode(data).decode(), "expected_sha256":hashlib.sha256(data).hexdigest()},
    )
    assert installed.status_code == 201, installed.text
    package_root = manager_root = app.state.tenant_plugin_packages.execution_info(
        organization_id, "crm.connector", "1.0.0"
    )["package_root"]
    from pathlib import Path
    (Path(package_root) / "src").mkdir()
    (Path(package_root) / "src" / "main.py").write_text("# launcher owns execution policy\n")

    mission = client.post(
        f"/organizations/{organization_id}/missions",
        headers=headers,
        json={
            "module_id":"crm.connector",
            "purpose":"Read CRM records",
            "capabilities":["crm.read"],
            "expires_at":(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),
            "max_steps":2,
        },
    )
    assert mission.status_code == 201, mission.text
    mission_id = mission.json()["mission_id"]

    executed = client.post(
        f"/organizations/{organization_id}/plugins/crm.connector/execute",
        headers=headers,
        json={
            "mission_id":mission_id,
            "version":"1.0.0",
            "permission":"crm.read",
            "action":"crm.list",
            "payload":{"limit":5},
        },
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()["executed"] is True
    assert executed.json()["sandbox_launcher_used"] is True
    assert executed.json()["os_isolation_verified"] is False
    assert executed.json()["output"]["accepted"] is True
    assert executed.json()["mission"]["used_steps"] == 1
    evidence = app.state.mission_store.list_receipts(tenant_id=organization_id)
    assert any(item["event_type"] == "plugin.execution.succeeded" for item in evidence)
    assert app.state.mission_store.verify_receipts(tenant_id=organization_id)["valid"] is True
