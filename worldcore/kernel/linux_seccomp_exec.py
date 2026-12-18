"""Trusted Linux seccomp stage: install libseccomp rules, then exec the plugin.

This module is intended to run *inside* the already-created filesystem and
namespace sandbox. The filter is loaded only after Bubblewrap has completed
its setup, so setup syscalls are not accidentally blocked.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import os
import platform
import sys
from collections.abc import Sequence


class SeccompInstallError(RuntimeError):
    """Raised when a syscall filter cannot be installed."""


_NATIVE_ARCH = {
    "x86_64": "SCMP_ARCH_X86_64",
    "aarch64": "SCMP_ARCH_AARCH64",
    "armv7l": "SCMP_ARCH_ARM",
    "i386": "SCMP_ARCH_X86",
    "i686": "SCMP_ARCH_X86",
}


def install_filter(
    *,
    mode: str,
    syscall_names: Sequence[str],
    errno_ret: int = 1,
) -> None:
    """Install a native-architecture libseccomp filter in the current process."""
    if not sys.platform.startswith("linux"):
        raise SeccompInstallError("seccomp installation is supported only on Linux")
    if mode not in {"allowlist", "denylist"}:
        raise ValueError("mode must be allowlist or denylist")
    if mode == "allowlist" and "execve" not in syscall_names:
        raise ValueError("allowlist must include execve so the filtered process can exec its target")
    if (
        isinstance(syscall_names, (str, bytes))
        or not isinstance(syscall_names, Sequence)
        or not syscall_names
        or any(not isinstance(name, str) or not name or "\x00" in name for name in syscall_names)
        or len(set(syscall_names)) != len(syscall_names)
    ):
        raise ValueError("syscall_names must be a non-empty sequence of unique names")
    if isinstance(errno_ret, bool) or not isinstance(errno_ret, int) or not 1 <= errno_ret <= 4095:
        raise ValueError("errno_ret must be a valid positive Linux errno")

    arch = _NATIVE_ARCH.get(platform.machine().lower())
    if arch is None:
        raise SeccompInstallError("native architecture is not supported by this installer")
    library_path = ctypes.util.find_library("seccomp")
    if not library_path:
        raise SeccompInstallError("libseccomp is not installed")

    lib = ctypes.CDLL(library_path, use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.restype = None
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint,
    ]
    lib.seccomp_rule_add.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_load.restype = ctypes.c_int

    act_allow = 0x7FFF0000
    act_errno = 0x00050000 | errno_ret
    default_action = act_errno if mode == "allowlist" else act_allow
    rule_action = act_allow if mode == "allowlist" else act_errno
    context = lib.seccomp_init(default_action)
    if not context:
        raise SeccompInstallError("libseccomp could not create a filter context")
    try:
        for name in syscall_names:
            number = lib.seccomp_syscall_resolve_name(name.encode("ascii", "strict"))
            if number < 0:
                raise SeccompInstallError(f"libseccomp does not recognize syscall: {name}")
            result = lib.seccomp_rule_add(context, rule_action, number, 0)
            if result != 0:
                raise SeccompInstallError(f"libseccomp could not add syscall rule: {name}")
        if lib.seccomp_load(context) != 0:
            error_number = ctypes.get_errno()
            raise SeccompInstallError(
                f"kernel rejected seccomp filter (errno {error_number})"
            )
    finally:
        lib.seccomp_release(context)


def exec_with_filter(
    *,
    mode: str,
    syscall_names: Sequence[str],
    command: Sequence[str],
    errno_ret: int = 1,
) -> None:
    if (
        isinstance(command, (str, bytes))
        or not isinstance(command, Sequence)
        or not command
        or any(not isinstance(item, str) or not item or "\x00" in item for item in command)
    ):
        raise ValueError("command must be a non-empty sequence of NUL-free strings")
    install_filter(mode=mode, syscall_names=syscall_names, errno_ret=errno_ret)
    os.execvpe(command[0], list(command), {
        "PATH": os.defpath,
        "WORLDCORE_PLUGIN_PROTOCOL": "worldcore.plugin.v1",
        "WORLDCORE_SECCOMP_ENFORCED": "1",
    })


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("allowlist", "denylist"), required=True)
    parser.add_argument("--errno-ret", type=int, default=1)
    parser.add_argument("--syscall", action="append", required=True)
    args, command = parser.parse_known_args()
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("a command is required after --")
    exec_with_filter(
        mode=args.mode,
        syscall_names=args.syscall,
        command=command,
        errno_ret=args.errno_ret,
    )
    return 127


if __name__ == "__main__":
    raise SystemExit(main())
