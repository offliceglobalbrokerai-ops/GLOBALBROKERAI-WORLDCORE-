"""Trusted Linux launcher shim: join a preconfigured cgroup before exec.

This helper is intended to be the first executable in a trusted launcher chain.
It attaches its own PID to cgroup.procs before replacing itself with the actual
sandbox runtime. It does not configure namespaces, seccomp, filesystem or
network policy; the downstream runtime must enforce those separately.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


class CgroupExecError(RuntimeError):
    """Raised when the launcher cannot enter its required cgroup."""


def attach_self_and_exec(cgroup_path: str | os.PathLike[str], argv: list[str]) -> None:
    """Attach this process to an existing managed cgroup, then exec argv."""
    if not isinstance(argv, list) or not argv or any(
        not isinstance(item, str) or not item for item in argv
    ):
        raise ValueError("argv must be a non-empty list of non-empty strings")
    if not sys.platform.startswith("linux"):
        raise CgroupExecError("cgroup launcher shim is supported only on Linux")
    try:
        group = Path(cgroup_path).resolve(strict=True)
        procs = group / "cgroup.procs"
        if not group.is_dir() or not procs.is_file():
            raise CgroupExecError("execution cgroup interface is unavailable")
        # Membership must be established before exec starts the untrusted runtime.
        procs.write_text(str(os.getpid()), encoding="ascii")
    except CgroupExecError:
        raise
    except OSError as exc:
        raise CgroupExecError("launcher could not join the required execution cgroup") from exc
    os.execvpe(
        argv[0],
        argv,
        {
            "PATH": os.defpath,
            "WORLDCORE_PLUGIN_PROTOCOL": "worldcore.plugin.v1",
            "WORLDCORE_CGROUP_ENFORCED": "1",
        },
    )


def main() -> int:
    if len(sys.argv) < 4 or sys.argv[2] != "--":
        raise SystemExit("usage: python -m worldcore.kernel.cgroup_exec CGROUP_PATH -- PROGRAM [ARG ...]")
    attach_self_and_exec(sys.argv[1], sys.argv[3:])
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
