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
