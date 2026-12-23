import hashlib
import io
import json
from pathlib import Path
import sqlite3
import zipfile

import pytest

from worldcore.plugins.tenant_packages import TenantPluginPackageManager
from worldcore.plugins.tenant_store import TenantPluginStore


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


@pytest.mark.parametrize(
    "tenant,plugin,data,digest,actor",
    [
        (None, "crm.connector", b"zip", "0" * 64, "user"),
        ("org", [], b"zip", "0" * 64, "user"),
        ("org", "crm.connector", "not-bytes", "0" * 64, "user"),
        ("org", "crm.connector", b"", "0" * 64, "user"),
        ("org", "crm.connector", b"zip", None, "user"),
        ("org", "crm.connector", b"zip", "0" * 64, {}),
    ],
)
def test_install_rejects_malformed_scope_and_payload(
    tmp_path, tenant, plugin, data, digest, actor
):
    metadata, manager = setup_manager(tmp_path)
    with pytest.raises(ValueError):
        manager.install(tenant, plugin, data, digest, actor)


@pytest.mark.parametrize(
    "tenant,plugin,version,actor",
    [
        (None, "crm.connector", "1.0.0", "user"),
        ("org", [], "1.0.0", "user"),
        ("org", "crm.connector", [], "user"),
        ("org", "crm.connector", "1.0.0", None),
    ],
)
def test_uninstall_rejects_malformed_scope_and_actor(
    tmp_path, tenant, plugin, version, actor
):
    metadata, manager = setup_manager(tmp_path)
    with pytest.raises(ValueError):
        manager.uninstall(tenant, plugin, version, actor)


def test_list_versions_rejects_malformed_scope(tmp_path):
    _, manager = setup_manager(tmp_path)
    with pytest.raises(ValueError):
        manager.list_versions("org", [])


def test_declaration_cannot_be_deleted_while_package_is_installed(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")

    with pytest.raises(ValueError, match="uninstall all"):
        metadata.delete("org-a", "crm.connector", "user-a")

    assert metadata.get("org-a", "crm.connector") is not None
    assert len(manager.list_versions("org-a", "crm.connector")) == 1

    manager.uninstall("org-a", "crm.connector", "1.0.0", "user-a")
    assert metadata.delete("org-a", "crm.connector", "user-a") is True


def test_install_rechecks_declaration_before_committing_package_metadata(tmp_path, monkeypatch):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    original_get = metadata.get

    def get_then_remove(tenant_id, plugin_id):
        declaration = original_get(tenant_id, plugin_id)
        metadata.delete(tenant_id, plugin_id, "user-a")
        return declaration

    monkeypatch.setattr(metadata, "get", get_then_remove)
    with pytest.raises(KeyError, match="removed during installation"):
        manager.install(
            "org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a"
        )

    assert manager.list_versions("org-a", "crm.connector") == []
    tenant_root = manager._tenant_root("org-a")
    assert not (tenant_root / "installed" / "crm.connector" / "1.0.0").exists()


def test_uninstall_restores_package_directory_when_database_transaction_fails(tmp_path, monkeypatch):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    original_path = Path(manager._record("org-a", "crm.connector", "1.0.0")["install_path"])
    def fail_audit(*args, **kwargs):
        raise RuntimeError("simulated audit write failure")

    monkeypatch.setattr(manager, "_audit", fail_audit)
    with pytest.raises(RuntimeError, match="simulated"):
        manager.uninstall("org-a", "crm.connector", "1.0.0", "user-a")

    assert original_path.is_dir()
    assert manager.list_versions("org-a", "crm.connector")
    assert manager.health("org-a", "crm.connector", "1.0.0")["healthy"] is True


def test_startup_recovers_interrupted_uninstall_before_database_commit(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    original = Path(manager._record("org-a", "crm.connector", "1.0.0")["install_path"])
    staged = manager._tenant_root("org-a") / ".removing" / "interrupted-op"
    staged.parent.mkdir(parents=True, exist_ok=True)
    original.rename(staged)

    with sqlite3.connect(manager.database_path) as db:
        db.execute(
            "INSERT INTO tenant_plugin_fs_ops VALUES (?,?,?,?,?,?,?)",
            ("interrupted-op", "org-a", "crm.connector", "1.0.0",
             str(original), str(staged), manager._now()),
        )

    recovered = TenantPluginPackageManager(manager.database_path, metadata)
    assert original.is_dir()
    assert not staged.exists()
    assert recovered.health("org-a", "crm.connector", "1.0.0")["healthy"] is True
    with sqlite3.connect(manager.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM tenant_plugin_fs_ops").fetchone()[0] == 0


def test_startup_finishes_uninstall_when_database_commit_already_happened(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    original = Path(manager._record("org-a", "crm.connector", "1.0.0")["install_path"])
    staged = manager._tenant_root("org-a") / ".removing" / "committed-op"
    staged.parent.mkdir(parents=True, exist_ok=True)
    original.rename(staged)

    with sqlite3.connect(manager.database_path) as db:
        db.execute(
            "DELETE FROM tenant_plugin_packages WHERE tenant_id=? AND plugin_id=? AND version=?",
            ("org-a", "crm.connector", "1.0.0"),
        )
        db.execute(
            "INSERT INTO tenant_plugin_fs_ops VALUES (?,?,?,?,?,?,?)",
            ("committed-op", "org-a", "crm.connector", "1.0.0",
             str(original), str(staged), manager._now()),
        )

    TenantPluginPackageManager(manager.database_path, metadata)
    assert not original.exists()
    assert not staged.exists()
    with sqlite3.connect(manager.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM tenant_plugin_fs_ops").fetchone()[0] == 0


def test_startup_removes_unreferenced_installed_package_directory(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    orphan = manager._tenant_root("org-a") / "installed" / "crm.connector" / "orphan-version"
    orphan.mkdir(parents=True)
    (orphan / "plugin.json").write_text("{}", encoding="utf-8")

    TenantPluginPackageManager(manager.database_path, metadata)
    assert not orphan.exists()


def test_startup_rejects_recovery_journal_not_matching_package_record(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    original = Path(manager._record("org-a", "crm.connector", "1.0.0")["install_path"])
    staged = manager._tenant_root("org-a") / ".removing" / "tampered-op"
    staged.parent.mkdir(parents=True, exist_ok=True)
    decoy = manager._tenant_root("org-a") / "unrelated"
    decoy.mkdir()
    with sqlite3.connect(manager.database_path) as db:
        db.execute(
            "INSERT INTO tenant_plugin_fs_ops VALUES (?,?,?,?,?,?,?)",
            ("tampered-op", "org-a", "crm.connector", "1.0.0",
             str(decoy), str(staged), manager._now()),
        )

    with pytest.raises(RuntimeError, match="does not match"):
        TenantPluginPackageManager(manager.database_path, metadata)
    assert original.is_dir()
    assert decoy.is_dir()


def test_startup_orphan_cleanup_does_not_follow_package_symlinks(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    outside = tmp_path / "outside-package"
    outside.mkdir()
    marker = outside / "keep.txt"
    marker.write_text("must remain", encoding="utf-8")
    plugin_root = manager._tenant_root("org-a") / "installed" / "crm.connector"
    plugin_root.mkdir(parents=True)
    link = plugin_root / "orphan-version"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (NotImplementedError, OSError):
        pytest.skip("directory symlinks are unavailable on this platform")

    TenantPluginPackageManager(manager.database_path, metadata)
    assert marker.read_text(encoding="utf-8") == "must remain"
    assert link.is_symlink()


def test_package_execution_path_is_derived_from_tenant_scoped_record(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")

    expected = manager._tenant_root("org-a") / "installed" / "crm.connector" / "1.0.0"
    assert Path(manager.get_install_path("org-a", "crm.connector", "1.0.0")) == expected.resolve()


def test_package_execution_path_rejects_database_path_substitution(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    manager.install("org-a", "crm.connector", data, hashlib.sha256(data).hexdigest(), "user-a")
    outside = tmp_path / "outside"
    outside.mkdir()

    with sqlite3.connect(manager.database_path) as db:
        db.execute(
            "UPDATE tenant_plugin_packages SET install_path=? "
            "WHERE tenant_id=? AND plugin_id=? AND version=?",
            (str(outside), "org-a", "crm.connector", "1.0.0"),
        )

    with pytest.raises(PermissionError, match="does not match"):
        manager.get_install_path("org-a", "crm.connector", "1.0.0")


def test_concurrent_tenant_package_installs_are_serialized(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    metadata, manager = setup_manager(tmp_path)
    metadata.register("org-a", "crm.connector", "1.0.0", "CRM", ["crm.read"], "user-a")
    data = package("crm.connector", "1.0.0", ["crm.read"])
    digest = hashlib.sha256(data).hexdigest()
    managers = [
        manager,
        TenantPluginPackageManager(manager.database_path, metadata),
    ]

    def install(candidate):
        try:
            return candidate.install("org-a", "crm.connector", data, digest, "user-a")
        except Exception as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(install, managers))

    assert sum(isinstance(result, dict) for result in results) == 1
    assert len(manager.list_versions("org-a", "crm.connector")) == 1
    assert manager.health("org-a", "crm.connector", "1.0.0")["healthy"] is True


def test_tenant_storage_rejects_directory_symlink_to_another_tenant(tmp_path):
    metadata, manager = setup_manager(tmp_path)
    tenant_a = manager._tenant_root("org-a")
    tenant_b_digest = hashlib.sha256(b"org-b").hexdigest()
    tenant_b = manager.root / tenant_b_digest
    try:
        tenant_b.symlink_to(tenant_a, target_is_directory=True)
    except (NotImplementedError, OSError):
        pytest.skip("directory symlinks are unavailable on this platform")

    with pytest.raises(PermissionError, match="must not be a symlink"):
        manager._tenant_root("org-b")

    assert tenant_a.is_dir()
