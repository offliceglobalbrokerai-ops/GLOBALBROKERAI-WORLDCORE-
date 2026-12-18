import pytest

from worldcore.kernel.linux_seccomp import LinuxSeccompPolicy, LinuxSeccompUnavailableError


def test_seccomp_policy_builds_oci_deny_profile():
    profile = LinuxSeccompPolicy(architectures=("SCMP_ARCH_X86_64", "SCMP_ARCH_AARCH64")).build_profile()
    assert profile["defaultAction"] == "SCMP_ACT_ALLOW"
    assert profile["architectures"] == ["SCMP_ARCH_X86_64", "SCMP_ARCH_AARCH64"]
    rule = profile["syscalls"][0]
    assert rule["action"] == "SCMP_ACT_ERRNO"
    assert rule["errnoRet"] == 1
    assert {"mount", "umount2", "ptrace", "bpf", "keyctl", "setns", "unshare"} <= set(rule["names"])


@pytest.mark.parametrize("architectures", [(), [], "", ["SCMP_ARCH_UNKNOWN"], ["SCMP_ARCH_X86_64", "SCMP_ARCH_X86_64"], [None]])
def test_seccomp_policy_rejects_invalid_architectures(architectures):
    with pytest.raises(ValueError, match="architectures"):
        LinuxSeccompPolicy(architectures=architectures)


@pytest.mark.parametrize("errno_ret", [0, -1, 4096, True, 1.5, "1"])
def test_seccomp_policy_rejects_invalid_errno(errno_ret):
    with pytest.raises(ValueError, match="errno_ret"):
        LinuxSeccompPolicy(errno_ret=errno_ret)


def test_seccomp_policy_refuses_non_linux_platform(monkeypatch):
    import worldcore.kernel.linux_seccomp as seccomp

    monkeypatch.setattr(seccomp.sys, "platform", "darwin")
    with pytest.raises(seccomp.LinuxSeccompUnavailableError, match="only on Linux"):
        seccomp.LinuxSeccompPolicy()

def test_seccomp_explicit_allowlist_uses_default_deny():
    profile = LinuxSeccompPolicy(
        allowed_syscalls=("read", "write", "exit", "exit_group")
    ).build_profile()
    assert profile["defaultAction"] == "SCMP_ACT_ERRNO"
    assert profile["defaultErrnoRet"] == 1
    assert profile["syscalls"] == [{
        "names": ["read", "write", "exit", "exit_group"],
        "action": "SCMP_ACT_ALLOW",
    }]


@pytest.mark.parametrize(
    "allowed_syscalls",
    [(), [], "", ["read", "read"], ["read;mount"], ["read\x00"], [None]],
)
def test_seccomp_allowlist_rejects_invalid_syscall_names(allowed_syscalls):
    with pytest.raises(ValueError, match="allowed_syscalls"):
        LinuxSeccompPolicy(allowed_syscalls=allowed_syscalls)


def test_seccomp_default_mode_remains_explicitly_permissive_denylist():
    policy = LinuxSeccompPolicy()
    assert policy.mode == "denylist"
    assert policy.build_profile()["defaultAction"] == "SCMP_ACT_ALLOW"

def test_seccomp_installer_argv_places_filter_stage_before_target_exec():
    policy = LinuxSeccompPolicy()
    argv = policy.build_exec_argv(
        ["/usr/bin/python3", "/plugin/entry.py"],
        python_executable="/usr/bin/python3",
    )
    assert argv[:5] == [
        "/usr/bin/python3",
        "-m",
        "worldcore.kernel.linux_seccomp_exec",
        "--mode",
        "denylist",
    ]
    assert argv[-3:] == ["--", "/usr/bin/python3", "/plugin/entry.py"]


def test_seccomp_allowlist_exec_argv_requires_execve():
    policy = LinuxSeccompPolicy(allowed_syscalls=("read", "write"))
    with pytest.raises(LinuxSeccompUnavailableError, match="must include execve"):
        policy.build_exec_argv(["/usr/bin/true"])


def test_seccomp_allowlist_exec_argv_accepts_execve():
    policy = LinuxSeccompPolicy(allowed_syscalls=("read", "write", "execve"))
    argv = policy.build_exec_argv(["/usr/bin/true"])
    assert "allowlist" in argv
    assert argv.count("--syscall") == 3
