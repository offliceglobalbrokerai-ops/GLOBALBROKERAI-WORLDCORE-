"""High-level local plugin package manager."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from worldcore.plugins.audit import PluginAuditLog
from worldcore.plugins.config import PluginPaths
from worldcore.plugins.health import check_plugin_directory
from worldcore.plugins.installer import PackageInstaller
from worldcore.plugins.operation_lock import plugin_manager_lock
from worldcore.plugins.storage import PluginStore


class PluginManager:
    def __init__(self, root: str | Path) -> None:
        self.paths = PluginPaths(Path(root))
        self.paths.prepare()
        self.store = PluginStore(self.paths.metadata)
        self.installer = PackageInstaller(self.paths.installed)
        self.audit = PluginAuditLog(self.paths.audit_log)

    def list_installed(self) -> list[dict[str, Any]]:
        records = self.store.load()
        return [records[key] for key in sorted(records)]

    def install(self, package_path: str | Path, *, expected_sha256: str | None = None) -> dict[str, object]:
        with plugin_manager_lock(self.paths.root):
            records = self.store.load()
            versions = {key: value["version"] for key, value in records.items()}
            installed = self.installer.install(
                package_path, expected_sha256=expected_sha256, installed_versions=versions
            )
            plugin_id = str(installed["plugin_id"])
            records[plugin_id] = {
                "plugin_id": plugin_id,
                "version": installed["version"],
                "path": installed["path"],
                "sha256": installed["sha256"],
                "manifest": installed["manifest"],
            }
            self.store.save(records)
            self.audit.record("install", plugin_id, version=installed["version"], sha256=installed["sha256"])
            return records[plugin_id]

    def uninstall(self, plugin_id: str) -> bool:
        with plugin_manager_lock(self.paths.root):
            records = self.store.load()
            record = records.get(plugin_id)
            if record is None:
                return False
            candidate = Path(record["path"])
            root = self.paths.installed.resolve()
            if candidate.is_symlink():
                raise ValueError("refusing to remove a symlinked plugin installation")
            path = candidate.resolve(strict=True)
            if root not in path.parents:
                raise ValueError("refusing to remove a path outside the plugin installation root")
            if not path.is_dir():
                raise ValueError("refusing to remove a non-directory plugin installation")
            shutil.rmtree(path)
            records.pop(plugin_id)
            self.store.save(records)
            self.audit.record("uninstall", plugin_id, version=record["version"])
            return True

    def health(self, plugin_id: str) -> dict[str, object] | None:
        record = self.store.load().get(plugin_id)
        if record is None:
            return None
        return check_plugin_directory(record["path"], plugin_id)
