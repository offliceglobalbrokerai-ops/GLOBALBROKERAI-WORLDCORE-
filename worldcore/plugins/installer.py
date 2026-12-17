"""Secure local ZIP package installer; it never executes installed plugin code."""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from worldcore.plugins.archive import extract_archive, inspect_archive
from worldcore.plugins.errors import PluginAlreadyInstalledError, PluginPackageError
from worldcore.plugins.package_manifest import PackageManifest
from worldcore.plugins.resolver import validate_dependencies
from worldcore.plugins.signing import verify_sha256


class PackageInstaller:
    def __init__(self, install_root: str | Path) -> None:
        self.install_root = Path(install_root)
        self.install_root.mkdir(parents=True, exist_ok=True)

    def install(
        self, package_path: str | Path, *, expected_sha256: str | None = None,
        installed_versions: dict[str, str] | None = None,
    ) -> dict[str, object]:
        package = Path(package_path)
        digest = verify_sha256(package, expected_sha256)
        with zipfile.ZipFile(package, "r") as archive:
            inspect_archive(archive)
            try:
                raw_manifest = json.loads(archive.read("plugin.json").decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
                raise PluginPackageError("plugin.json is invalid") from exc
            try:
                manifest = PackageManifest.from_dict(raw_manifest)
            except (TypeError, ValueError) as exc:
                raise PluginPackageError(str(exc)) from exc
            validate_dependencies(
                manifest.dependencies, installed_versions or {}, installing_id=manifest.plugin_id
            )
            target = self.install_root / manifest.plugin_id / manifest.version
            if target.exists():
                raise PluginAlreadyInstalledError(f"{manifest.plugin_id}@{manifest.version} already installed")
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = Path(tempfile.mkdtemp(prefix=".worldcore-plugin-", dir=target.parent))
            try:
                extract_archive(archive, temporary)
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary.replace(target)
            except Exception:
                shutil.rmtree(temporary, ignore_errors=True)
                raise
        return {
            "plugin_id": manifest.plugin_id,
            "version": manifest.version,
            "path": str(target),
            "sha256": digest,
            "manifest": manifest.to_dict(),
        }
