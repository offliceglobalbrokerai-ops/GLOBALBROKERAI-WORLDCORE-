"""Read-only integrity checks for installed plugin directories."""

from __future__ import annotations

import json
from pathlib import Path


def check_plugin_directory(path: str | Path, expected_id: str | None = None) -> dict[str, object]:
    root = Path(path)
    manifest_path = root / "plugin.json"
    if not root.is_dir():
        return {"healthy": False, "reason": "installation directory missing"}
    if not manifest_path.is_file():
        return {"healthy": False, "reason": "plugin.json missing"}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"healthy": False, "reason": "plugin.json unreadable"}
    if expected_id is not None and manifest.get("plugin_id") != expected_id:
        return {"healthy": False, "reason": "plugin identifier mismatch"}
    return {"healthy": True, "plugin_id": manifest.get("plugin_id")}
