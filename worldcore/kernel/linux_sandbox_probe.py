"""Host-side acceptance probe for the Linux plugin sandbox.

The probe checks prerequisites and executes bounded, harmless canaries. A
successful probe is evidence for this host only; it is not a security
certification and does not authorize plugin execution by itself.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import errno
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any


def _result(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"check": name, "passed": bool(passed), "detail": detail}


def _run(argv: list[str], *, timeout: float = 5.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, timeout=timeout, check=False,
        env={"PATH": os.defpath, "LANG": "C", "LC_ALL": "C"},
    )


def probe_linux_sandbox(
    *,
    bubblewrap: str | None = None,
    python_executable: str | None = None,
    cgroup_root: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Run non-destructive host checks; missing controls remain explicit blockers."""
    checks: list[dict[str, Any]] = []
    if not sys.platform.startswith("linux"):
        checks.append(_result("linux_host", False, "Linux is required"))
        return {"ready": False, "checks": checks}

    checks.append(_result("linux_host", True, f"platform={sys.platform}"))
    bwrap = bubblewrap or shutil.which("bwrap")
    python = python_executable or sys.executable
    bwrap_path = Path(bwrap).resolve() if bwrap else None
    bwrap_ok = bool(bwrap_path and bwrap_path.is_file() and os.access(bwrap_path, os.X_OK))
    checks.append(_result(
        "bubblewrap_executable", bwrap_ok,
        str(bwrap_path) if bwrap_ok else "bwrap executable not found or not executable",
    ))

    seccomp_library = ctypes.util.find_library("seccomp")
    checks.append(_result(
        "libseccomp", bool(seccomp_library),
        seccomp_library or "libseccomp shared library not found",
    ))

    if bwrap_ok:
        try:
            completed = _run([
                str(bwrap_path), "--die-with-parent", "--new-session",
                "--unshare-all", "--ro-bind", "/", "/", "--proc", "/proc",
                "--dev", "/dev", "--", "/usr/bin/true",
            ])
            checks.append(_result(
                "bubblewrap_namespace_canary", completed.returncode == 0,
                "isolated canary exited 0" if completed.returncode == 0
                else f"canary exit={completed.returncode}: {completed.stderr[-500:]}",
            ))
        except (OSError, subprocess.TimeoutExpired) as exc:
            checks.append(_result("bubblewrap_namespace_canary", False, type(exc).__name__))

    if seccomp_library:
        code = (
            "import ctypes,errno; libc=ctypes.CDLL(None,use_errno=True); "
            "libc.ptrace.restype=ctypes.c_long; ctypes.set_errno(0); "
            "result=libc.ptrace(0,0,0,0); "
            "raise SystemExit(0 if result == -1 and ctypes.get_errno() == errno.EPERM else 9)"
        )
        try:
            completed = _run([
                python, "-m", "worldcore.kernel.linux_seccomp_exec",
                "--mode", "denylist", "--syscall", "ptrace",
                "--", python, "-c", code,
            ])
            checks.append(_result(
                "seccomp_deny_canary", completed.returncode == 0,
                "ptrace was denied with EPERM" if completed.returncode == 0
                else f"seccomp canary exit={completed.returncode}: {completed.stderr[-500:]}",
            ))
        except (OSError, subprocess.TimeoutExpired) as exc:
            checks.append(_result("seccomp_deny_canary", False, type(exc).__name__))

    if cgroup_root is None:
        checks.append(_result(
            "cgroup_v2_controllers", False,
            "WORLDCORE_PLUGIN_CGROUP_ROOT is not configured",
        ))
    else:
        root = Path(cgroup_root)
        try:
            resolved = root.resolve(strict=True)
            controllers = set((resolved / "cgroup.controllers").read_text(encoding="ascii").split())
            enabled = set((resolved / "cgroup.subtree_control").read_text(encoding="ascii").split())
            required = {"cpu", "memory", "pids"}
            passed = required.issubset(controllers) and required.issubset(enabled)
            checks.append(_result(
                "cgroup_v2_controllers", passed,
                "required cpu/memory/pids controllers are available and enabled"
                if passed else "required cpu/memory/pids controllers are missing or not enabled",
            ))
        except (OSError, RuntimeError) as exc:
            checks.append(_result("cgroup_v2_controllers", False, type(exc).__name__))

    ready = bool(checks) and all(item["passed"] for item in checks)
    return {
        "ready": ready,
        "host": {"platform": sys.platform, "machine": os.uname().machine},
        "checks": checks,
        "limitations": [
            "Host preflight is not an independent security audit.",
            "A successful canary does not verify every plugin workload or policy.",
            "Windows Job Object enforcement is not covered.",
            "Plugin execution must remain disabled until an operator-reviewed launcher is configured.",
        ],
    }


def main() -> int:
    root = os.environ.get("WORLDCORE_PLUGIN_CGROUP_ROOT")
    report = probe_linux_sandbox(cgroup_root=root)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
