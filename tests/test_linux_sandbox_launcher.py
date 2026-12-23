from pathlib import Path

import pytest

from worldcore.plugins import linux_sandbox_launcher as launcher


def test_launcher_requires_explicit_separator_and_exact_arguments():
    with pytest.raises(launcher.LinuxSandboxUnavailable, match="requires"):
        launcher._parse_arguments(["/tmp/package", "main.py"])
    with pytest.raises(launcher.LinuxSandboxUnavailable, match="argument contract"):
        launcher._parse_arguments(["one", "two", "--", "/tmp/package", "main.py"])


def test_launcher_rejects_entrypoint_traversal(tmp_path):
    (tmp_path / "main.py").write_text("print('{}')", encoding="utf-8")
    with pytest.raises(launcher.LinuxSandboxUnavailable, match="safe relative"):
        launcher._parse_arguments(["--", str(tmp_path), "../outside.py"])


def test_launcher_rejects_entrypoint_symlink_escape(tmp_path):
    outside = tmp_path.parent / "outside.py"
    outside.write_text("print('{}')", encoding="utf-8")
    package = tmp_path / "package"
    package.mkdir()
    (package / "main.py").symlink_to(outside)
    with pytest.raises(launcher.LinuxSandboxUnavailable, match="escapes"):
        launcher._parse_arguments(["--", str(package), "main.py"])


def test_launcher_only_accepts_python_entrypoints(tmp_path):
    (tmp_path / "main.sh").write_text("echo '{}'", encoding="utf-8")
    with pytest.raises(launcher.LinuxSandboxUnavailable, match="Python entrypoints"):
        launcher._parse_arguments(["--", str(tmp_path), "main.sh"])


def test_bubblewrap_command_enforces_isolation_and_read_only_package(tmp_path):
    command = launcher.build_bwrap_command(
        "/usr/bin/bwrap", tmp_path, Path("main.py"), "/usr/bin/python3", 17
    )
    assert "--unshare-all" in command
    assert "--die-with-parent" in command
    assert "--new-session" in command
    assert "--cap-drop" in command
    assert "ALL" in command
    assert "--disable-userns" in command
    assert "--seccomp" in command
    assert command[command.index("--seccomp") + 1] == "17"
    assert "--ro-bind" in command
    assert str(tmp_path) in command
    assert "/workspace" in command
    assert "--tmpfs" in command
    assert "/tmp" in command
    assert "--clearenv" in command
    assert "--share-net" not in command


def test_launcher_fails_closed_when_bubblewrap_is_missing(tmp_path, monkeypatch, capsys):
    (tmp_path / "main.py").write_text("print('{}')", encoding="utf-8")
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    assert launcher.main(["--", str(tmp_path), "main.py"]) == 126
    assert "bubblewrap" in capsys.readouterr().err



def test_launcher_fails_closed_when_seccomp_policy_is_not_configured(
    tmp_path, monkeypatch, capsys
):
    (tmp_path / "main.py").write_text("print('{}')", encoding="utf-8")
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    monkeypatch.setattr(
        launcher.shutil, "which",
        lambda name: "/usr/bin/bwrap" if name == "bwrap" else "/usr/bin/python3",
    )
    monkeypatch.delenv("WORLDCORE_PLUGIN_SECCOMP_BPF", raising=False)
    assert launcher.main(["--", str(tmp_path), "main.py"]) == 126
    assert "SECCOMP_BPF" in capsys.readouterr().err


def test_launcher_rejects_unprotected_or_invalid_seccomp_policy(
    tmp_path, monkeypatch, capsys
):
    (tmp_path / "main.py").write_text("print('{}')", encoding="utf-8")
    policy = tmp_path / "policy.bpf"
    policy.write_bytes(b"12345678")
    policy.chmod(0o666)
    monkeypatch.setattr(launcher.sys, "platform", "linux")
    monkeypatch.setattr(
        launcher.shutil, "which",
        lambda name: "/usr/bin/bwrap" if name == "bwrap" else "/usr/bin/python3",
    )
    monkeypatch.setenv("WORLDCORE_PLUGIN_SECCOMP_BPF", str(policy))
    assert launcher.main(["--", str(tmp_path), "main.py"]) == 126
    assert "protected regular file" in capsys.readouterr().err
