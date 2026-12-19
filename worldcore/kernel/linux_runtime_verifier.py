"""Read-only, fail-closed verification of Linux sandbox state for a live process.

This verifier inspects kernel-exposed process, namespace, mount and cgroup
state. It does not launch workloads, configure controls, or replace an
independent security assessment. A passing result is a point-in-time probe.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from worldcore.kernel.cgroup_v2 import CgroupV2Limits


class LinuxRuntimeVerificationError(RuntimeError):
    """Raised when runtime state cannot be inspected or fails policy."""


class LinuxRuntimeVerifier:
    """Verify selected kernel-enforced controls for an already-running PID."""

    REQUIRED_NAMESPACES = ("user", "mnt", "pid", "net", "ipc", "uts")
    _CGROUP_PATH = re.compile(r"^/[A-Za-z0-9._/-]+$")

    def __init__(
        self,
        *,
        proc_root: str | os.PathLike[str] = "/proc",
        cgroup_root: str | os.PathLike[str],
    ) -> None:
        self.proc_root = Path(proc_root)
        self.cgroup_root = Path(cgroup_root).resolve(strict=True)
        if not self.cgroup_root.is_dir():
            raise ValueError("cgroup_root must be an existing directory")

    @staticmethod
    def _positive_pid(pid: int) -> int:
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            raise ValueError("pid must be a positive integer")
        return pid

    def _read_text(self, path: Path, label: str, *, encoding: str = "utf-8") -> str:
        try:
            return path.read_text(encoding=encoding)
        except (OSError, UnicodeError) as exc:
            raise LinuxRuntimeVerificationError(f"cannot inspect {label}") from exc

    def _process_start_time(self, process: Path) -> str:
        """Read Linux proc stat field 22 to detect PID reuse during inspection."""
        raw = self._read_text(process / "stat", "process identity")
        closing = raw.rfind(")")
        if closing < 0:
            raise LinuxRuntimeVerificationError("malformed process identity record")
        fields = raw[closing + 1 :].split()
        # The suffix starts at field 3 (state), so field 22 is index 19.
        if len(fields) <= 19 or not fields[19].isdigit():
            raise LinuxRuntimeVerificationError("malformed process start-time field")
        return fields[19]

    def verify(
        self,
        pid: int,
        *,
        expected_cgroup_relative_path: str,
        limits: CgroupV2Limits,
    ) -> dict[str, Any]:
        """Return a fail-closed, timestamped report for a live sandbox PID."""
        pid = self._positive_pid(pid)
        if not isinstance(limits, CgroupV2Limits):
            raise TypeError("limits must be CgroupV2Limits")
        if (
            not isinstance(expected_cgroup_relative_path, str)
            or not self._CGROUP_PATH.fullmatch(expected_cgroup_relative_path)
            or ".." in expected_cgroup_relative_path.split("/")
            or expected_cgroup_relative_path == "/"
        ):
            raise ValueError("expected_cgroup_relative_path must be a safe absolute cgroup path")

        process = self.proc_root / str(pid)
        start_time_before = self._process_start_time(process)
        status_text = self._read_text(process / "status", "process status")
        status: dict[str, str] = {}
        for line in status_text.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                status[key] = value.strip()

        checks: dict[str, bool] = {
            "no_new_privileges": status.get("NoNewPrivs") == "1",
            "seccomp_filter_mode": status.get("Seccomp") == "2",
        }

        host_ns = self.proc_root / "self" / "ns"
        target_ns = process / "ns"
        for namespace in self.REQUIRED_NAMESPACES:
            try:
                host_inode = os.stat(host_ns / namespace).st_ino
                target_inode = os.stat(target_ns / namespace).st_ino
                checks[f"isolated_{namespace}_namespace"] = host_inode != target_inode
            except OSError as exc:
                raise LinuxRuntimeVerificationError(
                    f"cannot inspect {namespace} namespace"
                ) from exc

        cgroup_text = self._read_text(process / "cgroup", "process cgroup membership")
        memberships = [
            line.split(":", 2)[2]
            for line in cgroup_text.splitlines()
            if line.startswith("0::") and line.count(":") >= 2
        ]
        checks["expected_cgroup_membership"] = (
            len(memberships) == 1 and memberships[0] == expected_cgroup_relative_path
        )

        try:
            group = (
                self.cgroup_root / expected_cgroup_relative_path.lstrip("/")
            ).resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise LinuxRuntimeVerificationError("expected cgroup does not exist") from exc
        if group == self.cgroup_root or self.cgroup_root not in group.parents:
            raise LinuxRuntimeVerificationError("resolved cgroup is outside the delegated root")

        try:
            members = (group / "cgroup.procs").read_text(encoding="ascii").split()
            checks["pid_attached_to_cgroup"] = str(pid) in members
            expected_values = {
                "cpu.max": f"{limits.cpu_quota_us} {limits.cpu_period_us}",
                "memory.max": str(limits.memory_max_bytes),
                "pids.max": str(limits.pids_max),
            }
            for filename, expected in expected_values.items():
                actual = (group / filename).read_text(encoding="ascii").strip()
                checks[f"cgroup_{filename.replace('.', '_')}_matches"] = actual == expected
        except (OSError, UnicodeError) as exc:
            raise LinuxRuntimeVerificationError(
                "cannot inspect cgroup enforcement state"
            ) from exc

        mountinfo = self._read_text(process / "mountinfo", "process mount table")
        root_mounts = []
        for line in mountinfo.splitlines():
            fields = line.split()
            if len(fields) > 6 and fields[4] == "/":
                root_mounts.append(fields[5].split(","))
        checks["root_filesystem_read_only"] = bool(root_mounts) and all(
            "ro" in options for options in root_mounts
        )

        start_time_after = self._process_start_time(process)
        checks["stable_process_identity"] = start_time_before == start_time_after
        blockers = sorted(name for name, passed in checks.items() if not passed)

        body: dict[str, Any] = {
            "status": "verified" if not blockers else "blocked",
            "verified": not blockers,
            "pid": pid,
            "process_start_time_ticks": start_time_before,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "checks": dict(sorted(checks.items())),
            "blockers": blockers,
            "limitations": [
                "This is a point-in-time observation of one process, not a continuous monitor.",
                "It does not prove application-level tenant isolation or prevent later reconfiguration.",
                "It does not replace independent penetration testing or a complete threat assessment.",
            ],
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        body["report_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return body

    def verify_or_raise(
        self,
        pid: int,
        *,
        expected_cgroup_relative_path: str,
        limits: CgroupV2Limits,
    ) -> dict[str, Any]:
        """Return the report only when every required runtime check passes."""
        report = self.verify(
            pid,
            expected_cgroup_relative_path=expected_cgroup_relative_path,
            limits=limits,
        )
        if not report["verified"]:
            raise LinuxRuntimeVerificationError(
                "runtime verification blocked: " + ", ".join(report["blockers"])
            )
        return report
