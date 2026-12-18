import pytest

from worldcore.kernel.linux_filesystem import LinuxFilesystemPolicy


def test_filesystem_policy_builds_read_only_root_and_writable_tmpfs():
    policy = LinuxFilesystemPolicy(
        bubblewrap_executable="/usr/bin/bwrap",
        rootfs="/opt/worldcore/rootfs",
        working_directory="/workspace",
        scratch_directory="/tmp",
    )
    argv = policy.build_argv(["/usr/bin/python3", "/workspace/plugin.py"])
    assert argv == [
        "/usr/bin/bwrap",
        "--die-with-parent",
        "--new-session",
        "--unshare-all",
        "--ro-bind", "/opt/worldcore/rootfs", "/",
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--chdir", "/workspace",
        "--",
        "/usr/bin/python3", "/workspace/plugin.py",
    ]


@pytest.mark.parametrize("path", ["", "relative/path", " /tmp", "/tmp ", "bad\\x00path"])
def test_filesystem_policy_rejects_noncanonical_paths(path):
    with pytest.raises(ValueError):
        LinuxFilesystemPolicy(rootfs=path)


@pytest.mark.parametrize("scratch", ["/", "/proc", "/dev", "/sys"])
def test_filesystem_policy_rejects_critical_scratch_mounts(scratch):
    with pytest.raises(ValueError, match="critical filesystem"):
        LinuxFilesystemPolicy(scratch_directory=scratch)


@pytest.mark.parametrize("command", ["", [], ["python", ""], ["python", "bad\\x00arg"], ["python", None]])
def test_filesystem_policy_rejects_invalid_commands(command):
    with pytest.raises(ValueError, match="command"):
        LinuxFilesystemPolicy().build_argv(command)


def test_filesystem_policy_refuses_non_linux_platform(monkeypatch):
    import worldcore.kernel.linux_filesystem as filesystem

    monkeypatch.setattr(filesystem.sys, "platform", "darwin")
    with pytest.raises(filesystem.LinuxFilesystemUnavailableError, match="only on Linux"):
        filesystem.LinuxFilesystemPolicy()
