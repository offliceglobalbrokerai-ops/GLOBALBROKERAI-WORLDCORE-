"""OCI-compatible Linux seccomp deny policy builder; does not install filters."""
from __future__ import annotations

from collections.abc import Sequence
import sys


class LinuxSeccompUnavailableError(RuntimeError):
    """Raised when a seccomp profile cannot be safely constructed."""


class LinuxSeccompPolicy:
    """Build a conservative OCI seccomp profile for a trusted OCI runtime."""

    SUPPORTED_ARCHITECTURES = {
        "SCMP_ARCH_X86",
        "SCMP_ARCH_X86_64",
        "SCMP_ARCH_X32",
        "SCMP_ARCH_ARM",
        "SCMP_ARCH_AARCH64",
        "SCMP_ARCH_MIPS",
        "SCMP_ARCH_MIPS64",
        "SCMP_ARCH_MIPS64N32",
        "SCMP_ARCH_PPC",
        "SCMP_ARCH_PPC64",
        "SCMP_ARCH_PPC64LE",
        "SCMP_ARCH_S390",
        "SCMP_ARCH_S390X",
    }

    DENIED_SYSCALLS = (
        "add_key",
        "bpf",
        "delete_module",
        "finit_module",
        "init_module",
        "kexec_file_load",
        "kexec_load",
        "keyctl",
        "mount",
        "move_mount",
        "open_by_handle_at",
        "perf_event_open",
        "pivot_root",
        "process_vm_readv",
        "process_vm_writev",
        "ptrace",
        "reboot",
        "request_key",
        "setns",
        "swapon",
        "swapoff",
        "umount2",
        "unshare",
    )

    def __init__(
        self,
        *,
        architectures: Sequence[str] = ("SCMP_ARCH_X86_64",),
        errno_ret: int = 1,
    ) -> None:
        if not sys.platform.startswith("linux"):
            raise LinuxSeccompUnavailableError("seccomp policy is supported only on Linux")
        if (
            isinstance(architectures, (str, bytes))
            or not isinstance(architectures, Sequence)
            or not architectures
            or any(not isinstance(item, str) or item not in self.SUPPORTED_ARCHITECTURES for item in architectures)
            or len(set(architectures)) != len(architectures)
        ):
            raise ValueError("architectures must be a non-empty sequence of unique supported OCI architectures")
        if isinstance(errno_ret, bool) or not isinstance(errno_ret, int) or not 1 <= errno_ret <= 4095:
            raise ValueError("errno_ret must be a valid positive Linux errno value")
        self.architectures = tuple(architectures)
        self.errno_ret = errno_ret

    def build_profile(self) -> dict[str, object]:
        """Return an OCI Runtime Specification seccomp profile document."""
        return {
            "defaultAction": "SCMP_ACT_ALLOW",
            "architectures": list(self.architectures),
            "syscalls": [
                {
                    "names": list(self.DENIED_SYSCALLS),
                    "action": "SCMP_ACT_ERRNO",
                    "errnoRet": self.errno_ret,
                }
            ],
        }
