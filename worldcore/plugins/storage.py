"""Atomic JSON metadata storage for installed plugins."""

from __future__ import annotations

import json
import os
import tempfile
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
            if self.path.is_symlink():
                raise ValueError("plugin store must not be a symlink")
            if not self.path.exists():
                return {}
            if not self.path.is_file():
                raise ValueError("plugin store must be a regular file")
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise TypeError("plugin store must contain a JSON object")
            return data

    def save(self, data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            raise TypeError("plugin store must contain a JSON object")
        with self._lock:
            if self.path.is_symlink():
                raise ValueError("plugin store must not be a symlink")
            if self.path.exists() and not self.path.is_file():
                raise ValueError("plugin store must be a regular file")

            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=self.path.parent,
            )
            temporary = Path(temporary_name)
            try:
                with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                    json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
                    stream.write("\\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
                if hasattr(os, "O_DIRECTORY"):
                    directory_fd = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        os.fsync(directory_fd)
                    finally:
                        os.close(directory_fd)
            except Exception:
                try:
                    temporary.unlink()
                except FileNotFoundError:
                    pass
                raise
