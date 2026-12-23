"""Fail-closed Linux plugin launcher backed by bubblewrap.

The launcher creates fresh user, PID, network, IPC, UTS and cgroup namespaces,
exposes only a read-only runtime and plugin package, and provides a private
temporary directory. It is an OS isolation boundary, not a complete security
certification; operators must keep bubblewrap and the host kernel patched.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path


class LinuxSandboxUnavailable(RuntimeError):
    """Raised when the host cannot provide the required Linux isolation."""


def _existing_runtime_mounts() -> list[str]:
    mounts: list[str] = []
    for path in ("/usr", "/bin", "/lib", "/lib64"):
        candidate = Path(path)
        if candidate.exists():
            mounts.extend(("--ro-bind", path, path))
    for path in ("/etc/ld.so.cache", "/etc/ssl/certs", "/etc/alternatives"):
        candidate = Path(path)
        if candidate.exists():
            if candidate.is_dir():
                mounts.extend(("--ro-bind", path, path))
            else:
                mounts.extend(("--ro-bind", path, path))
    return mounts


def _parse_arguments(argv: list[str]) -> tuple[Path | None, Path, Path]:
    try:
        separator = argv.index("--")
    except ValueError as exc:
        raise LinuxSandboxUnavailable("launcher requires '-- PACKAGE_ROOT ENTRYPOINT'") from exc
    prefix = argv[:separator]
    target = argv[separator + 1 :]
    if len(target) != 2 or len(prefix) > 1:
        raise LinuxSandboxUnavailable("invalid launcher argument contract")
    cgroup_path = Path(prefix[0]) if prefix else None
    root = Path(target[0]).resolve(strict=True)
    relative = Path(target[1])
    if not root.is_dir():
        raise LinuxSandboxUnavailable("plugin package root is not a directory")
    if relative.is_absolute() or not relative.parts or any(
        part in {"", ".", ".."} for part in relative.parts
    ):
        raise LinuxSandboxUnavailable("plugin entrypoint must be a safe relative path")
    entrypoint = (root / relative).resolve(strict=True)
    if not entrypoint.is_file() or not entrypoint.is_relative_to(root):
        raise LinuxSandboxUnavailable("plugin entrypoint escapes the package root")
    if entrypoint.suffix != ".py":
        raise LinuxSandboxUnavailable(
            "the built-in Linux launcher currently accepts Python entrypoints only"
        )
    return cgroup_path, root, relative


def build_bwrap_command(
    bwrap: str, root: Path, entrypoint: Path, python: str, seccomp_fd: int
) -> list[str]:
    """Build the complete namespace/filesystem isolation command."""
    command = [
        bwrap,
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--seccomp",
        str(seccomp_fd),
        "--disable-userns",
        *_existing_runtime_mounts(),
        "--ro-bind",
        str(root),
        "/workspace",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--dir",
        "/home",
        "--clearenv",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "TMPDIR",
        "/tmp",
        "--setenv",
        "PYTHONNOUSERSITE",
        "1",
        "--chdir",
        "/workspace",
        "--",
        python,
        "-I",
        "/workspace/" + entrypoint.as_posix(),
    ]
    return command


def main(argv: list[str] | None = None) -> int:
    if not sys.platform.startswith("linux"):
        print("WORLDCORE sandbox unavailable: Linux is required", file=sys.stderr)
        return 126
    try:
        cgroup_path, root, relative = _parse_arguments(
            list(sys.argv[1:] if argv is None else argv)
        )
        bwrap = shutil.which("bwrap")
        if not bwrap:
            raise LinuxSandboxUnavailable("bubblewrap (bwrap) is not installed")
        python_candidate = shutil.which("python3")
        if not python_candidate:
            raise LinuxSandboxUnavailable("system python3 is not installed")
        python = str(Path(python_candidate).resolve(strict=True))
        if not any(
            Path(python).is_relative_to(Path(base))
            for base in ("/usr", "/bin", "/lib", "/lib64")
        ):
            raise LinuxSandboxUnavailable(
                "Python interpreter is outside the read-only runtime mounts"
            )
        if cgroup_path is not None:
            resolved_cgroup = cgroup_path.resolve(strict=True)
            if not resolved_cgroup.is_dir() or not (resolved_cgroup / "cgroup.procs").is_file():
                raise LinuxSandboxUnavailable(
                    "provided cgroup path is not a delegated cgroup v2 group"
                )
            # Attach the trusted launcher before it creates the untrusted child,
            # then read back membership so a failed write cannot look successful.
            procs_file = resolved_cgroup / "cgroup.procs"
            launcher_pid = os.getpid()
            procs_file.write_text(str(launcher_pid), encoding="ascii")
            members = {
                int(value)
                for value in procs_file.read_text(encoding="ascii").split()
                if value.isdecimal()
            }
            if launcher_pid not in members:
                raise LinuxSandboxUnavailable(
                    "cgroup v2 did not confirm trusted launcher membership"
                )
        seccomp_path = os.environ.get("WORLDCORE_PLUGIN_SECCOMP_BPF", "").strip()
        if not seccomp_path:
            raise LinuxSandboxUnavailable(
                "WORLDCORE_PLUGIN_SECCOMP_BPF must point to a reviewed compiled seccomp-BPF policy"
            )
        seccomp_fd = os.open(
            seccomp_path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        )
        try:
            seccomp_stat = os.fstat(seccomp_fd)
            if (
                not stat.S_ISREG(seccomp_stat.st_mode)
                or seccomp_stat.st_size < 8
                or seccomp_stat.st_size > 32_768
                or seccomp_stat.st_size % 8 != 0
                or seccomp_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            ):
                raise LinuxSandboxUnavailable(
                    "seccomp-BPF policy must be a protected regular file containing 1..4096 sock_filter instructions"
                )
            command = build_bwrap_command(bwrap, root, relative, python, seccomp_fd)
            completed = subprocess.run(
                command,
                stdin=sys.stdin.buffer,
                stdout=sys.stdout.buffer,
                stderr=sys.stderr.buffer,
                check=False,
                shell=False,
                close_fds=True,
                pass_fds=(seccomp_fd,),
            )
        finally:
            os.close(seccomp_fd)
        return int(completed.returncode)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"WORLDCORE sandbox unavailable: {exc}", file=sys.stderr)
        return 126


if __name__ == "__main__":
    raise SystemExit(main())
