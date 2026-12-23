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
            if not (group / "cgroup.kill").exists() or not (group / "cgroup.events").exists():
                raise CgroupV2UnavailableError(
                    "kernel cgroup v2 group-kill and event verification interfaces are required"
                )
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
            (group / "cgroup.procs").write_text(str(pid), encoding="ascii")
        except OSError as exc:
            raise CgroupV2UnavailableError("failed to attach launcher to execution cgroup") from exc

    def kill(self, group: Path, *, timeout_seconds: float = 2.0) -> None:
        """Kill every task in the group and verify that no descendants remain."""
        self._validate_group(group)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be positive")
        try:
            (group / "cgroup.kill").write_text("1", encoding="ascii")
        except OSError as exc:
            raise CgroupV2UnavailableError(
                "cgroup v2 group-wide kill is unavailable; refusing to assume descendants stopped"
            ) from exc

        deadline = time.monotonic() + timeout_seconds
        events_file = group / "cgroup.events"
        while True:
            try:
                events = events_file.read_text(encoding="ascii").splitlines()
            except OSError as exc:
                raise CgroupV2UnavailableError("cannot verify execution cgroup termination") from exc
            populated = next(
                (line.split()[1] for line in events if line.startswith("populated ")),
                None,
            )
            if populated == "0":
                return
            if populated != "1":
                raise CgroupV2UnavailableError("execution cgroup returned an invalid populated state")
            if time.monotonic() >= deadline:
                raise CgroupV2UnavailableError(
                    "execution cgroup still contains tasks after group-wide kill"
                )
            time.sleep(0.01)

    def remove(self, group: Path) -> None:
        """Remove an empty execution group; never recursively delete cgroup contents."""
        self._validate_group(group)
        try:
            group.rmdir()
        except OSError as exc:
            raise CgroupV2UnavailableError("execution cgroup is not empty or cannot be removed") from exc

    def _validate_group(self, group: Path) -> None:
        try:
            resolved = group.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise CgroupV2UnavailableError("execution cgroup does not exist") from exc
        if resolved.parent != self.root or not resolved.name.startswith("worldcore-"):
            raise ValueError("group is outside the managed execution cgroup namespace")
