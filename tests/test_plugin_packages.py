import json
import zipfile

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
    try:
        manager.install(package, expected_sha256="0" * 64)
    except Exception as exc:
        assert "SHA-256" in str(exc)
    else:
        raise AssertionError("digest mismatch must fail")
