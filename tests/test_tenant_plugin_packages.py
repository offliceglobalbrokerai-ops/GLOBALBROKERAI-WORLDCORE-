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


def package(plugin_id, version, permissions):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("plugin.json", json.dumps({
            "plugin_id": plugin_id, "version": version,
            "description": "test package", "permissions": permissions,
        }))
        archive.writestr("README.md", "metadata-only package")
    return stream.getvalue()


def setup_manager(tmp_path):
    db = tmp_path / "worldcore.sqlite"
    metadata = TenantPluginStore(db)
    manager = TenantPluginPackageManager(db, metadata)
    return metadata, manager


def test_in_memory_tenant_package_and_metadata_stores_persist_operations(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    metadata = TenantPluginStore(":memory:")
    manager = TenantPluginPackageManager(":memory:", metadata)
    metadata.register("org-memory", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-memory", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    assert metadata.get("org-memory", "crm.connector")["permissions"] == ["crm.read"]
    assert len(manager.list_versions("org-memory", "crm.connector")) == 1
    assert manager.verify_for_runtime("org-memory", "crm.connector", "1.0.0")["verified"] is True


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


def test_publisher_signature_rejects_wrong_ed25519_signature_length(tmp_path):
    trust = PublisherTrustRegistry(tmp_path / "trust-invalid-length.sqlite")
    trust.register_publisher("acme", "Acme Publisher", "admin")
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust.register_key("acme", "release-1", base64.b64encode(public).decode(), "admin")
    trust.activate_key("acme", "release-1", "reviewer")
    with pytest.raises(PermissionError, match="signature verification failed"):
        trust.verify_package("acme", "release-1", b"package", base64.b64encode(b"short").decode())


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


def test_optional_signed_package_keeps_revocation_enforced_at_runtime(tmp_path):
    db = tmp_path / "optional-signed.sqlite"
    metadata = TenantPluginStore(db)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    trust = PublisherTrustRegistry(tmp_path / "optional-trust.sqlite")
    trust.register_publisher("acme", "Acme Publisher", "platform-admin")
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    trust.register_key("acme", "release-1", base64.b64encode(public).decode(), "platform-admin")
    trust.activate_key("acme", "release-1", "security-reviewer")
    manager = TenantPluginPackageManager(db, metadata, trust_registry=trust, signature_required=False)
    data = package("crm.connector", "1.0.0", ["crm.read"])
    signature = base64.b64encode(private.sign(data)).decode()
    manager.install(
        "org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a",
        publisher_id="acme", key_id="release-1", signature_b64=signature,
    )
    assert manager.verify_for_runtime("org-a", "crm.connector", "1.0.0")["verified"] is True
    trust.revoke_key("acme", "release-1", "security-admin")
    with pytest.raises(PermissionError, match="not active"):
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


def test_runtime_reverification_rejects_symlinked_installed_files(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    result = manager.install(
        "org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a"
    )
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("must not be reachable through the package tree", encoding="utf-8")
    link = Path(result["path"]) / "linked-secret.txt"
    link.symlink_to(outside)

    with pytest.raises(PermissionError, match="symbolic links"):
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
