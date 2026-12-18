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
        "--clearenv",
        "--setenv", "PATH", "/usr/bin:/bin",
        "--setenv", "HOME", "/tmp",
        "--unshare-all",
        "--ro-bind", "/opt/worldcore/rootfs", "/",
        "--proc", "/proc",
        "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--chdir", "/workspace",
        "--",
        "/usr/bin/python3", "/workspace/plugin.py",
    ]


@pytest.mark.parametrize("path", ["", "relative/path", " /tmp", "/tmp ", "bad\x00path"])
def test_filesystem_policy_rejects_noncanonical_paths(path):
    with pytest.raises(ValueError):
        LinuxFilesystemPolicy(rootfs=path)


@pytest.mark.parametrize("scratch", ["/", "/proc", "/dev", "/sys"])
def test_filesystem_policy_rejects_critical_scratch_mounts(scratch):
    with pytest.raises(ValueError, match="must be /tmp or /var/tmp"):
        LinuxFilesystemPolicy(scratch_directory=scratch)


@pytest.mark.parametrize("command", ["", [], ["python", ""], ["python", "bad\x00arg"], ["python", None]])
def test_filesystem_policy_rejects_invalid_commands(command):
    with pytest.raises(ValueError, match="command"):
        LinuxFilesystemPolicy(rootfs="/opt/plugin-root").build_argv(command)


def test_filesystem_policy_refuses_non_linux_platform(monkeypatch):
    import worldcore.kernel.linux_filesystem as filesystem

    monkeypatch.setattr(filesystem.sys, "platform", "darwin")
    with pytest.raises(filesystem.LinuxFilesystemUnavailableError, match="only on Linux"):
        filesystem.LinuxFilesystemPolicy(rootfs="/opt/plugin-root")


def test_filesystem_policy_rejects_host_root_as_plugin_rootfs():
    with pytest.raises(ValueError, match="dedicated plugin filesystem"):
        LinuxFilesystemPolicy(rootfs="/")


def test_filesystem_policy_rejects_path_traversal_segments():
    with pytest.raises(ValueError, match="normalized path"):
        LinuxFilesystemPolicy(rootfs="/opt/plugin/../host")
