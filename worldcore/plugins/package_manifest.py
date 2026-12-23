"""Validated manifest format for distributable WORLDCORE plugins."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath, PureWindowsPath
from typing import Any

from worldcore.plugins.versions import parse_version

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")


@dataclass(frozen=True)
class PackageManifest:
    plugin_id: str
    version: str
    description: str = ""
    permissions: tuple[str, ...] = ()
    dependencies: dict[str, str] = field(default_factory=dict)
    entrypoint: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PackageManifest:
        if not isinstance(data, dict):
            raise TypeError("manifest must be a JSON object")
        plugin_id = data.get("plugin_id")
        version = data.get("version")
        description = data.get("description", "")
        permissions = data.get("permissions", [])
        dependencies = data.get("dependencies", {})
        entrypoint = data.get("entrypoint")
        if not isinstance(plugin_id, str) or not _IDENTIFIER.fullmatch(plugin_id):
            raise ValueError("plugin_id must be a lowercase identifier")
        if not isinstance(version, str):
            raise TypeError("version is required and must be a string")
        parse_version(version)
        if not isinstance(description, str) or len(description) > 500:
            raise ValueError("description must be a string of at most 500 characters")
        if not isinstance(permissions, list) or any(
            not isinstance(item, str) or not _IDENTIFIER.fullmatch(item) for item in permissions
        ):
            raise ValueError("permissions must be lowercase capability identifiers")
        if len(set(permissions)) != len(permissions):
            raise ValueError("permissions must be unique")
        if not isinstance(dependencies, dict):
            raise TypeError("dependencies must be an object")
        for dep_id, dep_version in dependencies.items():
            if not isinstance(dep_id, str) or not _IDENTIFIER.fullmatch(dep_id):
                raise ValueError("invalid dependency identifier")
            if not isinstance(dep_version, str):
                raise TypeError("dependency versions must be strings")
            if dep_version != "*":
                parse_version(dep_version)
        if entrypoint is not None:
            if not isinstance(entrypoint, str) or not entrypoint:
                raise ValueError("entrypoint must be a safe relative path")
            entry_path = PurePosixPath(entrypoint)
            windows_path = PureWindowsPath(entrypoint)
            if (
                "\\" in entrypoint
                or ":" in entrypoint
                or entry_path.is_absolute()
                or windows_path.is_absolute()
                or bool(windows_path.drive)
                or not entry_path.parts
                or entry_path.as_posix() != entrypoint
                or any(part in {"", ".", ".."} for part in entry_path.parts)
            ):
                raise ValueError("entrypoint must be a canonical safe relative path")
        return cls(
            plugin_id,
            version,
            description,
            tuple(permissions),
            dict(dependencies),
            entrypoint,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "plugin_id": self.plugin_id,
            "version": self.version,
            "description": self.description,
            "permissions": list(self.permissions),
            "dependencies": dict(sorted(self.dependencies.items())),
            "entrypoint": self.entrypoint,
        }
