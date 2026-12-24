"""Linux cgroup v2 resource controls for trusted sandbox launchers.

The launcher must create/configure a group and attach itself before starting
untrusted plugin code. This module is not a namespace, filesystem, syscall or
network sandbox and must not be used as a substitute for those controls.
"""
from __future__ import annotations

import hashlib
import math
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path


class CgroupV2UnavailableError(RuntimeError):
    """Raised when a delegated cgroup v2 hierarchy cannot enforce the policy."""


@dataclass(frozen=True)
class CgroupV2Limits:
    cpu_quota_us: int = 100_000
    cpu_period_us: int = 100_000
    memory_max_bytes: int = 268_435_456
    pids_max: int = 64

    def __post_init__(self) -> None:
        for name in ("cpu_quota_us", "cpu_period_us", "memory_max_bytes", "pids_max"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if self.cpu_quota_us > self.cpu_period_us * 1_000:
            raise ValueError("cpu_quota_us exceeds the supported CPU quota range")


class CgroupV2Manager:
    """Manage per-execution groups under an operator-delegated cgroup v2 root."""

    REQUIRED_CONTROLLERS = frozenset({"cpu", "memory", "pids"})

    def __init__(self, delegated_root: str | os.PathLike[str]) -> None:
        if not sys.platform.startswith("linux"):
            raise CgroupV2UnavailableError("cgroup v2 is supported only on Linux")
        try:
            root = Path(delegated_root).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise CgroupV2UnavailableError("delegated cgroup root is unavailable") from exc
        if not root.is_dir():
            raise CgroupV2UnavailableError("delegated cgroup root must be a directory")
        controllers_file = root / "cgroup.controllers"
        try:
            available = frozenset(controllers_file.read_text(encoding="ascii").split())
        except OSError as exc:
            raise CgroupV2UnavailableError("cgroup v2 controller interface is unavailable") from exc
        missing = self.REQUIRED_CONTROLLERS - available
        if missing:
            raise CgroupV2UnavailableError(
                "required cgroup v2 controllers are unavailable: " + ",".join(sorted(missing))
            )

        # A controller listed in cgroup.controllers is available, but it is
        # not exposed to child cgroups until enabled in subtree_control.
        # Fail closed rather than creating a group whose resource files cannot
        # actually enforce the requested limits.
        subtree_control = root / "cgroup.subtree_control"
        try:
            enabled = frozenset(subtree_control.read_text(encoding="ascii").split())
        except OSError as exc:
            raise CgroupV2UnavailableError(
                "cgroup v2 subtree controller interface is unavailable"
            ) from exc
        to_enable = self.REQUIRED_CONTROLLERS - enabled
        if to_enable:
            try:
                subtree_control.write_text(
                    " ".join(f"+{name}" for name in sorted(to_enable)),
                    encoding="ascii",
                )
                enabled = frozenset(subtree_control.read_text(encoding="ascii").split())
            except OSError as exc:
                raise CgroupV2UnavailableError(
                    "failed to enable delegated cgroup v2 controllers"
                ) from exc
        if not self.REQUIRED_CONTROLLERS.issubset(enabled):
            raise CgroupV2UnavailableError(
                "cgroup v2 did not enable all required child controllers"
            )
        self.root = root

    @staticmethod
    def _group_name(execution_id: str) -> str:
        if not isinstance(execution_id, str) or not execution_id or execution_id != execution_id.strip():
            raise ValueError("execution_id must be a canonical non-empty string")
        return "worldcore-" + hashlib.sha256(execution_id.encode("utf-8")).hexdigest()[:32]

    def create(self, execution_id: str, limits: CgroupV2Limits) -> Path:
        """Create a group and apply/read back hard CPU, memory and process limits."""
        if not isinstance(limits, CgroupV2Limits):
            raise TypeError("limits must be CgroupV2Limits")
        group = self.root / self._group_name(execution_id)
        try:
            group.mkdir(mode=0o700)
            values = {
                "cpu.max": f"{limits.cpu_quota_us} {limits.cpu_period_us}",
                "memory.max": str(limits.memory_max_bytes),
                "pids.max": str(limits.pids_max),
            }
            for filename, value in values.items():
                (group / filename).write_text(value, encoding="ascii")
            for filename, expected in values.items():
                actual = (group / filename).read_text(encoding="ascii").strip()
                if actual != expected:
                    raise CgroupV2UnavailableError(f"cgroup v2 did not apply {filename}")
        except FileExistsError as exc:
            raise CgroupV2UnavailableError("execution cgroup already exists") from exc
        except (OSError, CgroupV2UnavailableError) as exc:
            try:
                group.rmdir()
            except OSError:
                pass
            if isinstance(exc, CgroupV2UnavailableError):
                raise
            raise CgroupV2UnavailableError("failed to configure execution cgroup") from exc
        return group

    def attach(self, group: Path, pid: int) -> None:
        """Attach the trusted launcher before it starts any untrusted child code."""
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            raise ValueError("pid must be a positive integer")
        self._validate_group(group)
        try:
            procs = group / "cgroup.procs"
            procs.write_text(str(pid), encoding="ascii")
            members = {
                int(value) for value in procs.read_text(encoding="ascii").split()
                if value.isdecimal()
            }
            if pid not in members:
                raise CgroupV2UnavailableError(
                    "cgroup v2 did not confirm launcher process membership"
                )
        except OSError as exc:
            raise CgroupV2UnavailableError("failed to attach launcher to execution cgroup") from exc

    def terminate_and_remove(self, group: Path, *, timeout_seconds: float = 2.0) -> None:
        """Kill residual members and remove only after kernel confirms emptiness."""
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be a positive number")
        self._validate_group(group)
        kill_file = group / "cgroup.kill"
        events_file = group / "cgroup.events"
        try:
            if not kill_file.is_file() or not events_file.is_file():
                raise CgroupV2UnavailableError("cgroup.kill and cgroup.events are required for verified cleanup")
            kill_file.write_text("1", encoding="ascii")
            deadline = time.monotonic() + timeout_seconds
            while True:
                events = events_file.read_text(encoding="ascii").splitlines()
                populated = next((line.split()[1] for line in events if line.startswith("populated ")), None)
                if populated == "0":
                    break
                if populated != "1":
                    raise CgroupV2UnavailableError("cgroup.events did not report a valid populated state")
                if time.monotonic() >= deadline:
                    raise CgroupV2UnavailableError("execution cgroup remained populated after termination")
                time.sleep(min(0.02, max(0.0, deadline - time.monotonic())))
            group.rmdir()
        except CgroupV2UnavailableError:
            raise
        except OSError as exc:
            raise CgroupV2UnavailableError("execution cgroup could not be terminated and removed safely") from exc

    def recover_orphaned_execution(self, execution_id: str) -> bool:
        """Terminate a stale execution's exact cgroup after durable lease recovery.

        The caller must first transition the execution out of the running state
        while holding the kernel store's exclusive recovery lock. The deterministic
        group name prevents cleanup from targeting an unrelated cgroup.
        """
        group_name = self._group_name(execution_id)
        group = self.root / group_name
        if not group.exists() and not group.is_symlink():
            return False
        if group.name != group_name:
            raise ValueError("execution cgroup identity does not match execution ID")
        self._validate_group(group)
        self.terminate_and_remove(group)
        return True

    def remove(self, group: Path) -> None:
        """Remove an empty execution group; never recursively delete cgroup contents."""
        self._validate_group(group)
        try:
            group.rmdir()
        except OSError as exc:
            raise CgroupV2UnavailableError("execution cgroup is not empty or cannot be removed") from exc

    def _validate_group(self, group: Path) -> None:
        if not isinstance(group, Path):
            raise TypeError("group must be a pathlib.Path")
        # Validate the lexical child path before resolving it. Resolving first
        # would allow a symlink named for execution A to redirect cleanup into
        # execution B's otherwise-valid cgroup directory.
        if group.parent != self.root or not (
            len(group.name) == len("worldcore-") + 32
            and group.name.startswith("worldcore-")
            and all(char in "0123456789abcdef" for char in group.name[len("worldcore-"):])
        ):
            raise ValueError("group is outside the managed execution cgroup namespace")
        try:
            if group.is_symlink():
                raise ValueError("execution cgroup path must not be a symbolic link")
            resolved = group.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise CgroupV2UnavailableError("execution cgroup does not exist") from exc
        if resolved != group or resolved.parent != self.root:
            raise ValueError("execution cgroup path does not match its managed identity")
