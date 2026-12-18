"""Fail-closed argv builder for Linux namespace isolation via util-linux unshare.

This module only constructs a command. It does not execute it or prove that
user namespaces are enabled. The trusted launcher must check the actual
runtime result and refuse plugin startup when namespace creation fails.
"""
from __future__ import annotations

from collections.abc import Sequence
import sys


class LinuxNamespaceUnavailableError(RuntimeError):
    """Raised when a namespace command cannot be safely constructed."""


class LinuxNamespacePolicy:
    """Build a rootless namespace command with all isolation flags mandatory."""

    REQUIRED_FLAGS = (
        "--user",
        "--map-root-user",
        "--mount",
        "--pid",
        "--fork",
        "--net",
        "--ipc",
        "--uts",
        "--mount-proc",
    )

    def __init__(self, unshare_executable: str = "unshare") -> None:
        if not sys.platform.startswith("linux"):
            raise LinuxNamespaceUnavailableError("Linux namespaces are supported only on Linux")
        if (
            not isinstance(unshare_executable, str)
            or not unshare_executable.strip()
            or unshare_executable != unshare_executable.strip()
        ):
            raise ValueError("unshare_executable must be a canonical non-empty string")
        self.unshare_executable = unshare_executable

    @staticmethod
    def _validate_command(command: Sequence[str]) -> tuple[str, ...]:
        if (
            isinstance(command, (str, bytes))
            or not isinstance(command, Sequence)
            or not command
            or any(not isinstance(item, str) or not item or "\x00" in item for item in command)
        ):
            raise ValueError("command must be a non-empty sequence of NUL-free strings")
        return tuple(command)

    def build_cgroup_launcher(self, python_executable: str) -> list[str]:
        """Build the supervisor prefix: cgroup shim first, then unshare.

        PluginProcessSupervisor appends "-- PACKAGE_ROOT ENTRYPOINT" to this
        prefix. The resulting chain attaches the shim to cgroup before exec,
        then asks unshare to create namespaces before starting the runtime.
        """
        if (
            not isinstance(python_executable, str)
            or not python_executable.strip()
            or python_executable != python_executable.strip()
            or "\\x00" in python_executable
        ):
            raise ValueError("python_executable must be a canonical non-empty path")
        return [
            python_executable,
            "-m",
            "worldcore.kernel.cgroup_exec",
            "{cgroup_path}",
            "--",
            self.unshare_executable,
            *self.REQUIRED_FLAGS,
        ]

    def build_argv(self, command: Sequence[str]) -> list[str]:
        """Return argv for unshare; caller must use shell=False and fail closed."""
        child = self._validate_command(command)
        return [
            self.unshare_executable,
            *self.REQUIRED_FLAGS,
            "--",
            *child,
        ]
