"""Filesystem layout configuration for the local plugin package manager."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PluginPaths:
    root: Path

    @property
    def packages(self) -> Path:
        return self.root / "packages"

    @property
    def installed(self) -> Path:
        return self.root / "installed"

    @property
    def metadata(self) -> Path:
        return self.root / "plugins.json"

    @property
    def audit_log(self) -> Path:
        return self.root / "audit.jsonl"

    def prepare(self) -> None:
        self.packages.mkdir(parents=True, exist_ok=True)
        self.installed.mkdir(parents=True, exist_ok=True)
