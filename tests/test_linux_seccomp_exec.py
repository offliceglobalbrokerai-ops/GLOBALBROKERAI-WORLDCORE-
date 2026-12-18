"""Unit tests for the fail-closed native seccomp installer stage."""
import pytest

from worldcore.kernel.linux_seccomp_exec import (
    SeccompInstallError,
    exec_with_filter,
    install_filter,
)


def test_installer_rejects_non_linux_before_loading_native_library(monkeypatch):
    import worldcore.kernel.linux_seccomp_exec as module

    monkeypatch.setattr(module.sys, "platform", "darwin")
    with pytest.raises(SeccompInstallError, match="only on Linux"):
        install_filter(mode="denylist", syscall_names=("ptrace",))


def test_allowlist_requires_execve_before_filter_installation():
    with pytest.raises(ValueError, match="execve"):
        install_filter(mode="allowlist", syscall_names=("read", "write"))


def test_installer_rejects_invalid_mode_and_duplicate_names():
    with pytest.raises(ValueError, match="mode"):
        install_filter(mode="invalid", syscall_names=("ptrace",))
    with pytest.raises(ValueError, match="unique names"):
        install_filter(mode="denylist", syscall_names=("ptrace", "ptrace"))


def test_exec_command_validation_happens_before_install(monkeypatch):
    import worldcore.kernel.linux_seccomp_exec as module

    def unexpected(**kwargs):
        raise AssertionError("filter must not be installed for invalid command")

    monkeypatch.setattr(module, "install_filter", unexpected)
    with pytest.raises(ValueError, match="command"):
        exec_with_filter(
            mode="denylist",
            syscall_names=("ptrace",),
            command=["/bin/true", "bad\x00arg"],
        )
