"""Portable, deterministic plugin lockfile serialization."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_lockfile(path: str | Path, plugins: dict[str, dict[str, Any]]) -> None:
    payload = {
        "format": 1,
        "plugins": {
            plugin_id: plugins[plugin_id]
            for plugin_id in sorted(plugins)
        },
    }
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\\n", encoding="utf-8")


def read_lockfile(path: str | Path) -> dict[str, dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if payload.get("format") != 1 or not isinstance(payload.get("plugins"), dict):
        raise ValueError("unsupported or malformed WORLDCORE plugin lockfile")
    return payload["plugins"]
