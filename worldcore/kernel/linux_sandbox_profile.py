"""Composition contract for the Linux plugin sandbox building blocks.

This module deliberately does not launch plugins. It composes the cgroup-first
Bubblewrap command and emits the separate OCI seccomp document, while making
the current integration gap explicit: Bubblewrap does not consume an OCI
seccomp JSON document through this argv interface. A complete launch is
therefore rejected until a reviewed adapter installs the syscall policy.
"""
from __future__ import annotations

from collections.abc import Sequence
import sys
from typing import Any

from worldcore.kernel.linux_filesystem import LinuxFilesystemPolicy
from worldcore.kernel.linux_seccomp import LinuxSeccompPolicy


class LinuxSandboxProfileError(RuntimeError):
    """Raised when the requested Linux sandbox cannot be fully composed."""


class LinuxSandboxProfile:
    """Compose filesystem and cgroup launch stages without overstating enforcement."""

    def __init__(
        self,
        *,
        filesystem: LinuxFilesystemPolicy,
        seccomp: LinuxSeccompPolicy,
    ) -> None:
        if not sys.platform.startswith("linux"):
            raise LinuxSandboxProfileError("the Linux sandbox profile is supported only on Linux")
        if not isinstance(filesystem, LinuxFilesystemPolicy):
            raise TypeError("filesystem must be a LinuxFilesystemPolicy")
        if not isinstance(seccomp, LinuxSeccompPolicy):
            raise TypeError("seccomp must be a LinuxSeccompPolicy")
        self.filesystem = filesystem
        self.seccomp = seccomp

    @staticmethod
    def _validate_executable(value: str, name: str) -> str:
        if (
            not isinstance(value, str)
            or not value.startswith("/")
            or value != value.strip()
            or "\x00" in value
        ):
            raise ValueError(f"{name} must be an absolute, canonical, NUL-free path")
        return value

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

    def build_cgroup_bubblewrap_argv(
        self,
        *,
        python_executable: str,
        command: Sequence[str],
        seccomp_python_executable: str = "/usr/bin/python3",
    ) -> list[str]:
        """Build cgroup-shim -> Bubblewrap -> plugin command, with no shell.

        Bubblewrap's own --unshare-all is used. Do not wrap this command in the
        separate util-linux unshare builder, which would duplicate namespaces.
        """
        python = self._validate_executable(python_executable, "python_executable")
        child = self._validate_command(command)
        filtered_child = self.seccomp.build_exec_argv(
            child, python_executable=seccomp_python_executable
        )
        bubblewrap_argv = self.filesystem.build_argv(filtered_child)
        return [
            python,
            "-m",
            "worldcore.kernel.cgroup_exec",
            "{cgroup_path}",
            "--",
            *bubblewrap_argv,
        ]

    def build_seccomp_profile(self) -> dict[str, Any]:
        """Return the OCI seccomp artifact; this method does not install it."""
        return self.seccomp.build_profile()

    @property
    def enforcement_status(self) -> dict[str, bool]:
        """Report integration facts, not operator configuration claims."""
        return {
            "cgroup_argv_composition_available": True,
            "bubblewrap_filesystem_argv_available": True,
            "bubblewrap_namespace_argv_available": True,
            "oci_seccomp_profile_available": True,
            "seccomp_installer_argv_available": True,
            "seccomp_installed_by_this_profile": False,
            "complete_sandbox_verified": False,
        }

    def require_complete_enforcement(self) -> None:
        """Fail closed until seccomp installation and runtime verification exist."""
        raise LinuxSandboxProfileError(
            "complete Linux sandbox is unavailable: seccomp installer argv is "
            "composed but runtime installation and kernel-level verification are not proven"
        )
