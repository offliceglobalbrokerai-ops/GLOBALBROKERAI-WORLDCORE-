"""OMEGA-managed local worker process lifecycle with fail-closed Linux hardening.

This is process supervision, not a complete sandbox. It applies no_new_privs and
resource limits, isolates process groups and workspaces, and restricts executable
selection. Filesystem namespaces, network namespaces, seccomp and separate OS
identities require an independently configured platform sandbox.
"""
from __future__ import annotations

import os
import re
import signal
import stat
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping


_AGENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


@dataclass(frozen=True, slots=True)
class WorkerLimits:
    cpu_seconds: int = 60
    address_space_bytes: int = 512 * 1024 * 1024
    file_size_bytes: int = 64 * 1024 * 1024
    open_files: int = 64
    processes: int = 16

    def __post_init__(self) -> None:
        for name in ("cpu_seconds", "address_space_bytes", "file_size_bytes", "open_files", "processes"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class WorkerLaunch:
    agent_id: str
    executable: str
    arguments: tuple[str, ...] = ()
    environment: Mapping[str, str] | None = None
    limits: WorkerLimits = WorkerLimits()


@dataclass(frozen=True, slots=True)
class WorkerStatus:
    agent_id: str
    pid: int
    running: bool
    return_code: int | None
    workspace: str


class SupervisorError(RuntimeError):
    """Raised when OMEGA cannot safely supervise a worker."""


class AgentProcessSupervisor:
    """Start only explicitly allowlisted executables under a private per-agent cwd."""

    def __init__(
        self,
        state_directory: str | Path,
        allowed_executables: tuple[str | Path, ...],
        *,
        audit: Callable[[str, dict[str, object]], None] | None = None,
    ) -> None:
        # CPython on Android reports sys.platform == "android" even though
        # Termux runs on the Linux kernel and exposes POSIX process primitives.
        # The bootstrap remains fail-closed: every required prctl/resource call
        # must succeed in the child before it can exec the worker.
        is_linux_kernel = sys.platform.startswith("linux") or sys.platform == "android"
        if os.name != "posix" or not is_linux_kernel:
            raise SupervisorError("hardened worker supervision requires a POSIX Linux kernel")
        if not allowed_executables:
            raise ValueError("at least one executable must be explicitly allowlisted")
        requested_root = Path(state_directory).expanduser().absolute()
        if requested_root.is_symlink():
            raise SupervisorError("supervisor state directory must not be a symlink")
        self.root = requested_root
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        root_stat = self.root.lstat()
        if not stat.S_ISDIR(root_stat.st_mode):
            raise SupervisorError("supervisor state directory must be a real directory")
        if root_stat.st_uid != os.getuid() or (root_stat.st_mode & 0o077):
            raise SupervisorError("supervisor state directory must be owned by this user and mode 0700")
        resolved: set[str] = set()
        for item in allowed_executables:
            candidate = Path(item).expanduser()
            if not candidate.is_absolute():
                raise ValueError("allowlisted executable paths must be absolute")
            path = candidate.resolve(strict=True)
            if not path.is_file() or not os.access(path, os.X_OK):
                raise ValueError(f"allowlisted executable is not executable: {path}")
            resolved.add(str(path))
        self._allowed = frozenset(resolved)
        self._audit = audit
        self._children: dict[str, subprocess.Popen[bytes]] = {}
        self._workspaces: dict[str, Path] = {}
        self._lock = threading.RLock()

    def _record(self, event: str, **details: object) -> None:
        if self._audit is not None:
            self._audit(event, {"authority": "OMEGA-OMNISHIELD-GENESIS", **details})

    def _workspace(self, agent_id: str) -> Path:
        if not isinstance(agent_id, str) or not _AGENT_ID.fullmatch(agent_id):
            raise ValueError("invalid agent identity")
        path = self.root / agent_id
        path.mkdir(mode=0o700, exist_ok=True)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or (info.st_mode & 0o077):
            raise SupervisorError("agent workspace must be owned by this user and mode 0700")
        return path

    def start(self, launch: WorkerLaunch) -> WorkerStatus:
        if not isinstance(launch, WorkerLaunch):
            raise TypeError("launch must be a WorkerLaunch")
        executable = str(Path(launch.executable).expanduser().resolve(strict=True))
        if executable not in self._allowed:
            raise SupervisorError("worker executable is not allowlisted")
        if not isinstance(launch.arguments, tuple) or any(
            not isinstance(arg, str) or "\x00" in arg for arg in launch.arguments
        ):
            raise ValueError("worker arguments must be a tuple of NUL-free strings")
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        if launch.environment:
            for key, value in launch.environment.items():
                if not isinstance(key, str) or not re.fullmatch(r"[A-Z_][A-Z0-9_]{0,63}", key):
                    raise ValueError("invalid worker environment key")
                if key not in {"LANG", "LC_ALL", "TZ"}:
                    raise ValueError(f"worker environment key is not allowlisted: {key}")
                if not isinstance(value, str) or "\x00" in value:
                    raise ValueError("worker environment values must be NUL-free strings")
                env[key] = value
        with self._lock:
            current = self._children.get(launch.agent_id)
            if current is not None and current.poll() is None:
                raise SupervisorError("agent already has a running process")
            workspace = self._workspace(launch.agent_id)
            env["HOME"] = str(workspace)
            bootstrap = Path(__file__).with_name("_worker_bootstrap.py").resolve(strict=True)
            limits = launch.limits
            limit_spec = ",".join(str(x) for x in (
                limits.cpu_seconds, limits.address_space_bytes, limits.file_size_bytes,
                limits.open_files, limits.processes,
            ))
            command = [sys.executable, "-I", "-S", str(bootstrap), executable, limit_spec, str(os.getpid()), *launch.arguments]
            # Preserve bootstrap diagnostics without exposing worker output
            # to the terminal or risking an unread PIPE deadlock.
            stderr_path = workspace / "worker.stderr.log"
            with stderr_path.open("ab", buffering=0) as stderr_log:
                process = subprocess.Popen(
                    command, cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=stderr_log,
                    close_fds=True, start_new_session=True, shell=False,
                )
            try:
                self._record("worker.started", agent_id=launch.agent_id, pid=process.pid, executable=executable)
            except Exception:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
                raise
            self._children[launch.agent_id] = process
            self._workspaces[launch.agent_id] = workspace
            return self.status(launch.agent_id)

    def status(self, agent_id: str) -> WorkerStatus:
        with self._lock:
            process = self._children.get(agent_id)
            if process is None:
                raise KeyError(agent_id)
            code = process.poll()
            return WorkerStatus(agent_id, process.pid, code is None, code, str(self._workspaces[agent_id]))

    def stop(self, agent_id: str, *, grace_seconds: float = 2.0) -> WorkerStatus:
        if not isinstance(grace_seconds, (int, float)) or not 0 <= grace_seconds <= 30:
            raise ValueError("grace_seconds must be between 0 and 30")
        with self._lock:
            process = self._children.get(agent_id)
            if process is None:
                raise KeyError(agent_id)
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=grace_seconds)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=5)
            self._record("worker.stopped", agent_id=agent_id, pid=process.pid, return_code=process.returncode)
            return self.status(agent_id)

    def stop_all(self, *, grace_seconds: float = 2.0) -> tuple[WorkerStatus, ...]:
        with self._lock:
            identities = tuple(self._children)
        return tuple(self.stop(agent_id, grace_seconds=grace_seconds) for agent_id in identities)

    def close(self) -> None:
        self.stop_all()
