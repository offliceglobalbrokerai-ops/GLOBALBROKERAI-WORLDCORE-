import pytest

from worldcore.kernel.linux_seccomp import LinuxSeccompPolicy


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
