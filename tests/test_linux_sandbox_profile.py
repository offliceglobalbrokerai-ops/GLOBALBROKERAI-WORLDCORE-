"""Tests for explicit Linux sandbox composition and fail-closed readiness."""
import sys

import pytest

from worldcore.kernel.linux_filesystem import LinuxFilesystemPolicy
from worldcore.kernel.linux_seccomp import LinuxSeccompPolicy
from worldcore.kernel.linux_sandbox_profile import (
    LinuxSandboxProfile,
    LinuxSandboxProfileError,
)


pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux-only policy")


def make_profile():
    filesystem = LinuxFilesystemPolicy(rootfs="/srv/worldcore/plugin-root")
    seccomp = LinuxSeccompPolicy()
    return LinuxSandboxProfile(filesystem=filesystem, seccomp=seccomp)


def test_cgroup_bubblewrap_argv_orders_cgroup_before_runtime():
    argv = make_profile().build_cgroup_bubblewrap_argv(
        python_executable="/usr/bin/python3",
        command=["/usr/bin/python3", "/plugin/entry.py"],
    )

    assert argv[:5] == [
        "/usr/bin/python3",
        "-m",
        "worldcore.kernel.cgroup_exec",
        "{cgroup_path}",
        "--",
    ]
    assert argv[5] == "/usr/bin/bwrap"
    assert "--ro-bind" in argv
    assert "--tmpfs" in argv
    assert "--unshare-all" in argv
    assert "unshare" not in argv
    assert "worldcore.kernel.linux_seccomp_exec" in argv
    assert "--mode" in argv
    assert "denylist" in argv
    assert "--syscall" in argv
    assert "ptrace" in argv
    assert argv.index("--unshare-all") < argv.index("worldcore.kernel.linux_seccomp_exec")


def test_seccomp_artifact_is_available_but_not_claimed_as_installed():
    profile = make_profile()
    seccomp = profile.build_seccomp_profile()

    assert seccomp["defaultAction"] == "SCMP_ACT_ALLOW"
    assert profile.enforcement_status["oci_seccomp_profile_available"] is True
    assert profile.enforcement_status["seccomp_installed_by_this_profile"] is False
    assert profile.enforcement_status["complete_sandbox_verified"] is False


def test_complete_enforcement_fails_closed_until_seccomp_adapter_exists():
    with pytest.raises(LinuxSandboxProfileError, match="runtime installation"):
        make_profile().require_complete_enforcement()


@pytest.mark.parametrize("value", ["python3", " /usr/bin/python3", "/usr/bin/python3\x00"])
def test_python_executable_must_be_absolute_and_canonical(value):
    with pytest.raises(ValueError):
        make_profile().build_cgroup_bubblewrap_argv(
            python_executable=value,
            command=["/usr/bin/python3", "/plugin/entry.py"],
        )


def test_plugin_command_rejects_empty_and_nul_arguments():
    profile = make_profile()
    with pytest.raises(ValueError):
        profile.build_cgroup_bubblewrap_argv(
            python_executable="/usr/bin/python3",
            command=["/usr/bin/python3", ""],
        )
    with pytest.raises(ValueError):
        profile.build_cgroup_bubblewrap_argv(
            python_executable="/usr/bin/python3",
            command=["/usr/bin/python3", "/plugin/entry.py\x00"],
        )
