import base64
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.tenant_store import TenantPluginStore
from worldcore.plugins.publisher_trust import PublisherTrustRegistry


def package(plugin_id, version, permissions, entrypoint=None):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("plugin.json", json.dumps({
            "plugin_id": plugin_id, "version": version,
            "description": "test package", "permissions": permissions,
            "entrypoint": entrypoint,
        }))
        archive.writestr("README.md", "metadata-only package")
        if entrypoint:
            archive.writestr(entrypoint, "# launcher-owned plugin entrypoint\\n")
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



def test_signature_required_install_verifies_before_accepting_package(tmp_path):
    db = tmp_path / "worldcore.sqlite"
    metadata = TenantPluginStore(db)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    trust = PublisherTrustRegistry(tmp_path / "publisher-trust.sqlite")
    trust.register_publisher("acme", "Acme Publisher", "platform-admin")
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust.register_key("acme", "release-1", base64.b64encode(public).decode(), "platform-admin")
    trust.activate_key("acme", "release-1", "security-reviewer")
    manager = TenantPluginPackageManager(db, metadata, trust_registry=trust, signature_required=True)
    data = package("crm.connector", "1.0.0", ["crm.read"])
    digest = hashlib.sha256(data).hexdigest()
    signature = base64.b64encode(private.sign(data)).decode()

    with pytest.raises(PermissionError):
        manager.install("org-a", "crm.connector", data, digest, "user-a")

    result = manager.install(
        "org-a", "crm.connector", data, digest, "user-a",
        publisher_id="acme", key_id="release-1", signature_b64=signature,
    )
    assert result["signature_verified"] is True
    assert result["publisher_id"] == "acme"
    assert result["publisher_key_id"] == "release-1"
    assert result["executed"] is False


def test_signature_required_install_rejects_tampered_package(tmp_path):
    db = tmp_path / "worldcore.sqlite"
    metadata = TenantPluginStore(db)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    trust = PublisherTrustRegistry(tmp_path / "publisher-trust.sqlite")
    trust.register_publisher("acme", "Acme Publisher", "platform-admin")
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust.register_key("acme", "release-1", base64.b64encode(public).decode(), "platform-admin")
    trust.activate_key("acme", "release-1", "security-reviewer")
    manager = TenantPluginPackageManager(db, metadata, trust_registry=trust, signature_required=True)
    data = package("crm.connector", "1.0.0", ["crm.read"])
    signature = base64.b64encode(private.sign(data)).decode()
    tampered = data + b"tampered"
    with pytest.raises(PermissionError):
        manager.install(
            "org-a", "crm.connector", tampered, hashlib.sha256(tampered).hexdigest(), "user-a",
            publisher_id="acme", key_id="release-1", signature_b64=signature,
        )
    assert manager.list_versions("org-a", "crm.connector") == []


def _signed_manager(tmp_path):
    db = tmp_path / "signed.sqlite"
    metadata = TenantPluginStore(db)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    trust = PublisherTrustRegistry(tmp_path / "trust.sqlite")
    trust.register_publisher("acme", "Acme Publisher", "platform-admin")
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust.register_key("acme", "release-1", base64.b64encode(public).decode(), "platform-admin")
    trust.activate_key("acme", "release-1", "security-reviewer")
    manager = TenantPluginPackageManager(db, metadata, trust_registry=trust, signature_required=True)
    data = package("crm.connector", "1.0.0", ["crm.read"])
    signature = base64.b64encode(private.sign(data)).decode()
    result = manager.install(
        "org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a",
        publisher_id="acme", key_id="release-1", signature_b64=signature,
    )
    return manager, trust, result


def test_runtime_reverification_rejects_revoked_publisher_key(tmp_path):
    manager, trust, _ = _signed_manager(tmp_path)
    assert manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")["verified"] is True
    trust.revoke_key("acme", "release-1", "security-admin")
    with pytest.raises(PermissionError, match="not active"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_runtime_reverification_rejects_modified_installed_files(tmp_path):
    manager, _, result = _signed_manager(tmp_path)
    assert manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")["verified"] is True
    (Path(result["path"]) / "README.md").write_text("modified after installation")
    with pytest.raises(PermissionError, match="installed package files were modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_runtime_reverification_rejects_modified_retained_archive(tmp_path):
    manager, _, _ = _signed_manager(tmp_path)
    row = manager._record("org-a", "crm.connector", "1.0.0")
    Path(row["archive_path"]).write_bytes(b"tampered archive")
    with pytest.raises(PermissionError, match="archive was modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")



def test_install_does_not_overwrite_or_delete_preexisting_archive(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    tenant_root = manager._tenant_root("org-a")
    archive_root = tenant_root / "archives"
    archive_root.mkdir(parents=True, exist_ok=True)
    archive_name = hashlib.sha256(b"crm.connector:1.0.0").hexdigest() + ".zip"
    archive_path = archive_root / archive_name
    original = b"pre-existing retained archive"
    archive_path.write_bytes(original)

    data = package("crm.connector", "1.0.0", ["crm.read"])
    with pytest.raises(FileExistsError):
        manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")

    assert archive_path.read_bytes() == original
    assert manager.list_versions("org-a", "crm.connector") == []



def test_runtime_integrity_is_checked_when_signature_is_not_required(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    result = manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    verification = manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")
    assert verification == {"verified": True, "signature_required": False}

    row = manager._record("org-a", "crm.connector", "1.0.0")
    Path(row["archive_path"]).write_bytes(b"tampered archive")
    with pytest.raises(PermissionError, match="archive was modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_runtime_rejects_modified_unsigned_install_tree(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    result = manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    (Path(result["path"]) / "README.md").write_text("tampered")
    with pytest.raises(PermissionError, match="installed package files were modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_unsigned_runtime_still_rejects_modified_installed_files(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    result = manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    assert manager.verify_for_runtime("org-a", "crm.connector", "1.0.0") == {
        "verified": True, "signature_required": False
    }
    (Path(result["path"]) / "README.md").write_text("tampered unsigned package")
    with pytest.raises(PermissionError, match="installed package files were modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_unsigned_runtime_still_rejects_modified_retained_archive(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    row = manager._record("org-a", "crm.connector", "1.0.0")
    Path(row["archive_path"]).write_bytes(b"tampered unsigned archive")
    with pytest.raises(PermissionError, match="retained package archive was modified"):
        manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")


def test_runtime_details_are_returned_only_after_manifest_integrity_verification(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"], entrypoint="main.py")
    result = manager.install(
        "org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a"
    )
    details = manager.verify_for_runtime(
        "org-a", "crm.connector", "1.0.0", include_runtime_details=True
    )
    assert details["verified"] is True
    assert details["package_root"] == result["path"]
    assert details["entrypoint"] == "main.py"


def test_tenant_plugin_execution_api_fails_closed_without_reviewed_sandbox(
    tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", raising=False)
    monkeypatch.delenv("WORLDCORE_PLUGIN_SANDBOX_REVIEWED", raising=False)
    database = tmp_path / "tenant-execution-api.sqlite3"
    application = create_app(database)
    client = TestClient(application)
    client.post("/auth/register", json={
        "email": "plugin-member@example.com", "display_name": "Plugin Member",
        "password": "a-long-secure-password",
    })
    login = client.post("/auth/login", json={
        "email": "plugin-member@example.com", "password": "a-long-secure-password",
    })
    user_id = login.json()["user"]["user_id"]
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    organization = application.state.organization_store.create_organization(
        name="Plugin Tenant", created_by="external-owner"
    )
    tenant_id = organization["organization_id"]
    application.state.organization_store.add_member(tenant_id, user_id, "member")
    application.state.tenant_plugin_store.register(
        tenant_id, "crm.connector", "1.0.0", "CRM connector", ["crm.read"], user_id
    )
    application.state.tenant_plugin_store.grant(
        tenant_id, "crm.connector", "crm.read", user_id
    )
    package_bytes = package(
        "crm.connector", "1.0.0", ["crm.read"], entrypoint="main.py"
    )
    application.state.tenant_plugin_packages.install(
        tenant_id, "crm.connector", package_bytes,
        hashlib.sha256(package_bytes).hexdigest(), user_id,
    )

    response = client.post(
        f"/organizations/{tenant_id}/plugins/crm.connector/executions",
        headers=headers,
        json={
            "version": "1.0.0", "permission": "crm.read",
            "payload": {"customer_ref": "customer-1"},
        },
    )
    assert response.status_code == 503
    assert application.state.kernel.registry.get(
        "tenant." + hashlib.sha256(
            f"{tenant_id}\\0crm.connector".encode()
        ).hexdigest()
    ) is None
