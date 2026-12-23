import json
import zipfile

import pytest

from worldcore.plugins.errors import PluginPackageError
from worldcore.plugins.manager import PluginManager


def make_package(tmp_path, plugin_id="hello-plugin"):
    package = tmp_path / f"{plugin_id}.zip"
    manifest = {
        "plugin_id": plugin_id,
        "version": "1.0.0",
        "description": "test package",
        "permissions": ["filesystem.read"],
        "dependencies": {},
    }
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("plugin.json", json.dumps(manifest))
        archive.writestr("README.md", "metadata-only package")
    return package


def test_install_list_health_and_uninstall(tmp_path):
    package = make_package(tmp_path)
    manager = PluginManager(tmp_path / "manager")
    installed = manager.install(package)
    assert installed["plugin_id"] == "hello-plugin"
    assert manager.health("hello-plugin")["healthy"] is True
    assert len(manager.list_installed()) == 1
    assert manager.uninstall("hello-plugin") is True
    assert manager.list_installed() == []


def test_package_digest_must_match(tmp_path):
    package = make_package(tmp_path)
    manager = PluginManager(tmp_path / "manager")
    with pytest.raises(PluginPackageError, match="SHA-256"):
        manager.install(package, expected_sha256="0" * 64)

def test_installer_rejects_plugin_directory_symlink(tmp_path):
    package = make_package(tmp_path)
    install_root = tmp_path / "manager"
    outside = tmp_path / "outside"
    install_root.mkdir()
    outside.mkdir()
    (install_root / "hello-plugin").symlink_to(outside, target_is_directory=True)

    manager = PluginManager(install_root)
    with pytest.raises(PluginPackageError, match="must not be a symlink|escaped"):
        manager.install(package)

    assert list(outside.iterdir()) == []


def test_installer_rejects_version_target_symlink(tmp_path):
    package = make_package(tmp_path)
    install_root = tmp_path / "manager"
    version_target = install_root / "hello-plugin" / "1.0.0"
    version_target.parent.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    version_target.symlink_to(outside, target_is_directory=True)

    manager = PluginManager(install_root)
    with pytest.raises(PluginPackageError, match="must not be a symlink"):
        manager.install(package)

    assert list(outside.iterdir()) == []

