import pytest

from worldcore.kernel.linux_namespaces import LinuxNamespacePolicy


def test_namespace_policy_builds_required_rootless_isolation_argv():
    policy = LinuxNamespacePolicy()
    argv = policy.build_argv(["/usr/bin/python3", "-m", "trusted_runtime"])
    assert argv == [
        "unshare",
        "--user",
        "--map-root-user",
        "--mount",
        "--pid",
        "--fork",
        "--net",
        "--ipc",
        "--uts",
        "--mount-proc",
        "--",
        "/usr/bin/python3",
        "-m",
        "trusted_runtime",
    ]


def test_namespace_policy_supports_explicit_unshare_path():
    policy = LinuxNamespacePolicy("/usr/bin/unshare")
    assert policy.build_argv(["/opt/worldcore/runtime"])[:1] == ["/usr/bin/unshare"]


@pytest.mark.parametrize(
    "command",
    [
        "",
        [],
        (),
        ["python", ""],
        ["python", "bad\x00argument"],
        ["python", None],
        123,
    ],
)
def test_namespace_policy_rejects_invalid_child_command(command):
    with pytest.raises(ValueError, match="command"):
        LinuxNamespacePolicy().build_argv(command)


@pytest.mark.parametrize("executable", ["", " unshare", "unshare ", None, 1])
def test_namespace_policy_rejects_invalid_unshare_executable(executable):
    with pytest.raises(ValueError, match="unshare_executable"):
        LinuxNamespacePolicy(executable)


def test_namespace_policy_refuses_non_linux_platform(monkeypatch):
    import worldcore.kernel.linux_namespaces as namespaces

    monkeypatch.setattr(namespaces.sys, "platform", "win32")
    with pytest.raises(namespaces.LinuxNamespaceUnavailableError, match="only on Linux"):
        namespaces.LinuxNamespacePolicy()


def test_cgroup_launcher_attaches_before_unshare_and_supervisor_arguments():
    policy = LinuxNamespacePolicy("/usr/bin/unshare")
    launcher = policy.build_cgroup_launcher("/usr/bin/python3")
    assert launcher == [
        "/usr/bin/python3",
        "-m",
        "worldcore.kernel.cgroup_exec",
        "{cgroup_path}",
        "--",
        "/usr/bin/unshare",
        *policy.REQUIRED_FLAGS,
    ]
    # The supervisor appends this suffix after the configured launcher.
    full_argv = [*launcher, "--", "/srv/plugins/sample", "main.py"]
    shim_separator = full_argv.index("--")
    unshare_separator = full_argv.index("--", shim_separator + 1)
    assert full_argv[shim_separator + 1] == "/usr/bin/unshare"
    assert full_argv[unshare_separator + 1:] == ["/srv/plugins/sample", "main.py"]


@pytest.mark.parametrize("python_executable", ["", " /usr/bin/python3", "/usr/bin/python3 ", "bad\\x00path"])
def test_cgroup_launcher_rejects_invalid_python_executable(python_executable):
    with pytest.raises(ValueError, match="python_executable"):
        LinuxNamespacePolicy().build_cgroup_launcher(python_executable)
