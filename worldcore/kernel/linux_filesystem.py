"""Fail-closed argv builder for a read-only Linux plugin filesystem via bubblewrap."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import PurePosixPath
import sys


class LinuxFilesystemUnavailableError(RuntimeError):
    """Raised when filesystem isolation cannot be safely configured."""


class LinuxFilesystemPolicy:
    """Build bubblewrap argv; this class does not execute or verify the runtime."""

    def __init__(
        self,
        *,
        bubblewrap_executable: str = "/usr/bin/bwrap",
        rootfs: str,
        working_directory: str = "/",
        scratch_directory: str = "/tmp",
    ) -> None:
        if not sys.platform.startswith("linux"):
            raise LinuxFilesystemUnavailableError("Linux filesystem isolation is supported only on Linux")
        self.bubblewrap_executable = self._absolute_path(bubblewrap_executable, "bubblewrap_executable")
        self.rootfs = self._absolute_path(rootfs, "rootfs")
        self.working_directory = self._absolute_path(working_directory, "working_directory")
        self.scratch_directory = self._absolute_path(scratch_directory, "scratch_directory")
        if self.rootfs == "/":
            raise ValueError("rootfs must be a dedicated plugin filesystem, never the host root")
        if self.scratch_directory not in {"/tmp", "/var/tmp"}:
            raise ValueError("scratch_directory must be /tmp or /var/tmp")

    @staticmethod
    def _absolute_path(value: str, name: str) -> str:
        if (
            not isinstance(value, str)
            or not value
            or value != value.strip()
            or not value.startswith("/")
            or "\x00" in value
        ):
            raise ValueError(f"{name} must be an absolute NUL-free path")
        parsed = PurePosixPath(value)
        if str(parsed) != value or any(part in {".", ".."} for part in parsed.parts):
            raise ValueError(f"{name} must be a normalized path without traversal segments")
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

    def build_argv(self, command: Sequence[str]) -> list[str]:
        """Build a Bubblewrap command with read-only root and tmpfs scratch."""
        child = self._validate_command(command)
        return [
            self.bubblewrap_executable,
            "--die-with-parent",
            "--new-session",
            "--clearenv",
            "--setenv", "PATH", "/usr/bin:/bin",
            "--setenv", "HOME", self.scratch_directory,
            "--unshare-all",
            "--ro-bind", self.rootfs, "/",
            "--proc", "/proc",
            "--dev", "/dev",
            "--tmpfs", self.scratch_directory,
            "--chdir", self.working_directory,
            "--",
            *child,
        ]
