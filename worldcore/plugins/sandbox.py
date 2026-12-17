"""Opt-in supervisor contract for externally isolated plugin processes.

This module does not claim to provide an OS sandbox. Operators must configure a
trusted sandbox launcher (for example, a container/runtime policy) that enforces
filesystem, network, syscall and resource isolation. Without that launcher,
plugin execution is disabled.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


class SandboxUnavailableError(RuntimeError):
    """Raised when no trusted external sandbox launcher is configured."""


class SandboxExecutionError(RuntimeError):
    """Raised when an isolated plugin process fails or violates the protocol."""


@dataclass(frozen=True)
class SandboxResult:
    plugin_id: str
    return_code: int
    output: dict[str, object]


class PluginProcessSupervisor:
    """Launch a plugin only through an operator-supplied isolation executable."""

    def __init__(
        self,
        launcher: Sequence[str] | None = None,
        *,
        timeout_seconds: float = 10.0,
        max_output_bytes: int = 65_536,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_output_bytes <= 0:
            raise ValueError("max_output_bytes must be positive")
        self._launcher = tuple(launcher or ())
        self.timeout_seconds = timeout_seconds
        self.max_output_bytes = max_output_bytes

    @classmethod
    def from_environment(cls) -> "PluginProcessSupervisor":
        raw = os.environ.get("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER", "").strip()
        if not raw:
            return cls()
        try:
            launcher = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("WORLDCORE_PLUGIN_SANDBOX_LAUNCHER must be a JSON argv array") from exc
        if (
            not isinstance(launcher, list)
            or not launcher
            or any(not isinstance(item, str) or not item for item in launcher)
        ):
            raise ValueError("sandbox launcher must be a non-empty JSON argv array")
        return cls(launcher)

    @property
    def enabled(self) -> bool:
        return bool(self._launcher)

    def execute(
        self,
        *,
        plugin_id: str,
        version: str,
        package_root: str | Path,
        entrypoint: str,
        payload: dict[str, object],
    ) -> SandboxResult:
        if not self.enabled:
            raise SandboxUnavailableError("plugin execution is disabled: no sandbox launcher configured")
        root = Path(package_root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError("package_root must be a directory")
        relative = Path(entrypoint)
        if relative.is_absolute() or not relative.parts or any(part in {"..", "."} for part in relative.parts):
            raise ValueError("entrypoint must be a safe relative path")
        target = (root / relative).resolve(strict=True)
        if not target.is_file() or not target.is_relative_to(root):
            raise ValueError("entrypoint must resolve to a file inside package_root")

        request = {
            "protocol": "worldcore.plugin.v1",
            "plugin_id": plugin_id,
            "version": version,
            "entrypoint": str(relative),
            "payload": payload,
        }
        try:
            completed = subprocess.run(
                [*self._launcher, "--", str(root), str(relative)],
                input=json.dumps(request, separators=(",", ":")),
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self.timeout_seconds,
                check=False,
                shell=False,
                cwd=root,
                env={"PATH": os.defpath, "WORLDCORE_PLUGIN_PROTOCOL": "worldcore.plugin.v1"},
            )
        except subprocess.TimeoutExpired as exc:
            raise SandboxExecutionError("plugin process exceeded its time limit") from exc
        except OSError as exc:
            raise SandboxExecutionError("sandbox launcher could not be started") from exc

        stdout = completed.stdout.encode("utf-8")
        stderr = completed.stderr.encode("utf-8")
        if len(stdout) > self.max_output_bytes or len(stderr) > self.max_output_bytes:
            raise SandboxExecutionError("plugin process output exceeded configured limit")
        if completed.returncode != 0:
            raise SandboxExecutionError(f"plugin process failed with exit code {completed.returncode}")
        try:
            output = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise SandboxExecutionError("plugin process returned invalid JSON") from exc
        if not isinstance(output, dict):
            raise SandboxExecutionError("plugin process response must be a JSON object")
        return SandboxResult(plugin_id, completed.returncode, output)
