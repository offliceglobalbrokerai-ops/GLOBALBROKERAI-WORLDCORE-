"""Build a deterministic-layout ZIP package from a plugin source directory."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from worldcore.plugins.package_manifest import PackageManifest


def build_package(source: str | Path, output: str | Path) -> Path:
    source_path = Path(source).resolve()
    manifest_path = source_path / "plugin.json"
    manifest = PackageManifest.from_dict(json.loads(manifest_path.read_text(encoding="utf-8")))
    output_path = Path(output).resolve()
    if output_path == source_path or source_path in output_path.parents:
        raise ValueError("package output must be outside the plugin source directory")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source_path.rglob("*")):
            if path.is_symlink():
                raise ValueError("plugin source cannot contain symbolic links")
            if path.is_file():
                relative = path.relative_to(source_path).as_posix()
                if relative.startswith("../"):
                    raise ValueError("plugin source path escapes root")
                archive.write(path, relative)
    return output_path
