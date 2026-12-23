"""Private child bootstrap: apply Linux limits and no_new_privs before exec."""
from __future__ import annotations

import ctypes
import os
import resource
import signal
import sys


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(126)
    executable = sys.argv[1]
    try:
        cpu, address_space, file_size, open_files, processes = (
            int(part) for part in sys.argv[2].split(",")
        )
        expected_parent = int(sys.argv[3])
    except (ValueError, TypeError):
        raise SystemExit(126) from None
    limits = (
        (resource.RLIMIT_CPU, cpu),
        (resource.RLIMIT_AS, address_space),
        (resource.RLIMIT_FSIZE, file_size),
        (resource.RLIMIT_NOFILE, open_files),
        (resource.RLIMIT_NPROC, processes),
        (resource.RLIMIT_CORE, 0),
    )
    try:
        for resource_id, value in limits:
            _soft, hard = resource.getrlimit(resource_id)
            ceiling = value if hard == resource.RLIM_INFINITY else min(value, hard)
            resource.setrlimit(resource_id, (ceiling, ceiling))
        os.umask(0o077)
        # Bind worker lifetime to the trusted OMEGA supervisor process.
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
        if os.getppid() != expected_parent:
            raise RuntimeError("OMEGA supervisor exited during worker startup")
        # PR_SET_NO_NEW_PRIVS: descendants cannot gain privileges through exec.
        if libc.prctl(38, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "prctl(PR_SET_NO_NEW_PRIVS) failed")
        os.execv(executable, [executable, *sys.argv[4:]])
    except Exception as exc:
        print(
            f"OMEGA worker bootstrap failed: {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        raise SystemExit(126) from None


if __name__ == "__main__":
    main()
