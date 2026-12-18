import os
import sys

import pytest

from worldcore.kernel.cgroup_exec import CgroupExecError, attach_self_and_exec


def test_attach_self_rejects_non_linux(monkeypatch, tmp_path):
    monkeypatch.setattr("worldcore.kernel.cgroup_exec.sys.platform", "darwin")
    with pytest.raises(CgroupExecError, match="Linux"):
        attach_self_and_exec(tmp_path, ["runner"])


def test_attach_self_requires_existing_cgroup_interface(tmp_path):
    with pytest.raises(CgroupExecError, match="interface"):
        attach_self_and_exec(tmp_path, ["runner"])


def test_attach_self_validates_argv(tmp_path):
    with pytest.raises(ValueError):
        attach_self_and_exec(tmp_path, [])
    with pytest.raises(ValueError):
        attach_self_and_exec(tmp_path, ["runner", ""])


def test_attach_self_writes_pid_before_exec(monkeypatch, tmp_path):
    procs = tmp_path / "cgroup.procs"
    procs.write_text("")
    observed = {}
    monkeypatch.setattr("worldcore.kernel.cgroup_exec.sys.platform", "linux")
    monkeypatch.setattr("worldcore.kernel.cgroup_exec.os.getpid", lambda: 4321)
    def fake_exec(file, argv, env):
        observed.update(file=file, argv=argv, env=env, membership=procs.read_text())
        raise RuntimeError("exec intercepted")
    monkeypatch.setattr("worldcore.kernel.cgroup_exec.os.execvpe", fake_exec)
    with pytest.raises(RuntimeError, match="intercepted"):
        attach_self_and_exec(tmp_path, ["runner", "--safe"])
    assert observed["membership"] == "4321"
    assert observed["argv"] == ["runner", "--safe"]
    assert observed["env"]["WORLDCORE_CGROUP_ENFORCED"] == "1"
