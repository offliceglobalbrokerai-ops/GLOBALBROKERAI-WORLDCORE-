"""Atomic JSON metadata storage for installed plugins."""

from __future__ import annotations

import json
import os
from pathlib import Path
from threading import RLock
from typing import Any


class PluginStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def load(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("plugin store must contain a JSON object")
            return data

    def save(self, data: dict[str, Any]) -> None:
        with self._lock:
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            temporary.write_text(
                json.dumps(data, indent=2, sort_keys=True) + "\\n", encoding="utf-8"
            )
            os.replace(temporary, self.path)
