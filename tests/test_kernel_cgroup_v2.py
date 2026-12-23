import os
import sys
from pathlib import Path
import pytest

from worldcore.kernel.cgroup_v2 import (
    CgroupV2Limits,
    CgroupV2Manager,
    CgroupV2UnavailableError,
)


def test_cgroup_limits_reject_invalid_values():
    for kwargs in (
        {"cpu_quota_us": 0},
        {"cpu_period_us": True},
        {"memory_max_bytes": -1},
        {"pids_max": 1.5},
        {"cpu_quota_us": 200_000_000, "cpu_period_us": 1},
    ):
        with pytest.raises(ValueError):
            CgroupV2Limits(**kwargs)


def test_cgroup_manager_requires_all_resource_controllers(tmp_path):
    (tmp_path / "cgroup.controllers").write_text("cpu memory")
    with pytest.raises(CgroupV2UnavailableError, match="pids"):
        CgroupV2Manager(tmp_path)


def test_cgroup_manager_requires_real_cgroup_interface(tmp_path):
    with pytest.raises(CgroupV2UnavailableError, match="interface"):
        CgroupV2Manager(tmp_path)


def _fake_cgroup_root(path):
    (path / "cgroup.controllers").write_text("cpu memory pids")
    (path / "cgroup.subtree_control").write_text("")
    return path


@pytest.mark.skipif(os.name != "posix", reason="Linux cgroup v2 is POSIX-specific")
def test_cgroup_manager_enables_required_controllers_in_delegated_root(tmp_path, monkeypatch):
    _fake_cgroup_root(tmp_path)
    original_write_text = type(tmp_path).write_text

    def emulate_kernel_control_file(path, data, *args, **kwargs):
        if path.name == "cgroup.subtree_control":
            # The real cgroupfs interprets +controller commands and reads
            # back the enabled controller names without the plus prefix.
            data = " ".join(token.removeprefix("+") for token in data.split())
        return original_write_text(path, data, *args, **kwargs)

    monkeypatch.setattr(type(tmp_path), "write_text", emulate_kernel_control_file)
    manager = CgroupV2Manager(tmp_path)
    assert manager.root == tmp_path.resolve()
    assert set((tmp_path / "cgroup.subtree_control").read_text().split()) == {
        "cpu", "memory", "pids"
    }


def test_cgroup_manager_fails_closed_when_subtree_controllers_cannot_be_enabled(tmp_path):
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    with pytest.raises(CgroupV2UnavailableError, match="subtree controller interface"):
        CgroupV2Manager(tmp_path)


def test_cgroup_manager_preserves_already_enabled_controllers(tmp_path, monkeypatch):
    _fake_cgroup_root(tmp_path)
    (tmp_path / "cgroup.subtree_control").write_text("cpu memory pids")
    def unexpected_write(*args, **kwargs):
        raise AssertionError("no write should be needed")
    monkeypatch.setattr(type(tmp_path), "write_text", unexpected_write)
    manager = CgroupV2Manager(tmp_path)
    assert manager.root == tmp_path.resolve()


def test_cgroup_group_name_rejects_noncanonical_identity():
    with pytest.raises(ValueError):
        CgroupV2Manager._group_name(" execution ")


def test_cgroup_manager_rejects_non_linux_platform(monkeypatch, tmp_path):
    monkeypatch.setattr("worldcore.kernel.cgroup_v2.sys.platform", "darwin")
    with pytest.raises(CgroupV2UnavailableError, match="Linux"):
        CgroupV2Manager(tmp_path)


def _configured_fake_manager(tmp_path, monkeypatch):
    _fake_cgroup_root(tmp_path)
    original_write_text = Path.write_text

    def emulate_kernel_control_file(path, data, *args, **kwargs):
        if path.name == "cgroup.subtree_control":
            data = " ".join(token.removeprefix("+") for token in data.split())
        return original_write_text(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", emulate_kernel_control_file)
    monkeypatch.setattr("worldcore.kernel.cgroup_v2.sys.platform", "linux")
    return CgroupV2Manager(tmp_path)


def test_attach_verifies_process_membership_readback(tmp_path, monkeypatch):
    manager = _configured_fake_manager(tmp_path, monkeypatch)
    group = manager.create("execution-readback", CgroupV2Limits())
    (group / "cgroup.procs").write_text("")
    manager.attach(group, 4321)
    assert (group / "cgroup.procs").read_text() == "4321"


def test_attach_fails_closed_when_membership_is_not_confirmed(tmp_path, monkeypatch):
    manager = _configured_fake_manager(tmp_path, monkeypatch)
    group = manager.create("execution-readback-failure", CgroupV2Limits())
    procs = group / "cgroup.procs"
    procs.write_text("")
    original_read_text = Path.read_text

    def hide_membership(path, *args, **kwargs):
        if path.name == "cgroup.procs":
            return ""
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", hide_membership)
    with pytest.raises(CgroupV2UnavailableError, match="membership"):
        manager.attach(group, 4321)



def test_terminate_and_remove_uses_kernel_cgroup_kill_and_waits_for_empty(tmp_path, monkeypatch):
    manager = _configured_fake_manager(tmp_path, monkeypatch)
    group = manager.create("execution-kill-cleanup", CgroupV2Limits())
    (group / "cgroup.kill").write_text("")
    (group / "cgroup.events").write_text("populated 0\\nfrozen 0\\n")
    original_rmdir = Path.rmdir

    def emulate_cgroupfs_rmdir(path):
        if path == group:
            for name in ("cpu.max", "memory.max", "pids.max", "cgroup.kill", "cgroup.events"):
                (path / name).unlink(missing_ok=True)
        return original_rmdir(path)

    monkeypatch.setattr(Path, "rmdir", emulate_cgroupfs_rmdir)
    manager.terminate_and_remove(group)
    assert not group.exists()


def test_terminate_and_remove_fails_closed_without_kernel_kill_interface(tmp_path, monkeypatch):
    manager = _configured_fake_manager(tmp_path, monkeypatch)
    group = manager.create("execution-no-kill-interface", CgroupV2Limits())
    (group / "cgroup.events").write_text("populated 0\\n")
    with pytest.raises(CgroupV2UnavailableError, match="cgroup.kill"):
        manager.terminate_and_remove(group)
    assert group.exists()


def test_terminate_and_remove_rejects_populated_group_timeout(tmp_path, monkeypatch):
    manager = _configured_fake_manager(tmp_path, monkeypatch)
    group = manager.create("execution-stuck-cleanup", CgroupV2Limits())
    (group / "cgroup.kill").write_text("")
    (group / "cgroup.events").write_text("populated 1\\n")
    with pytest.raises(CgroupV2UnavailableError, match="remained populated"):
        manager.terminate_and_remove(group, timeout_seconds=0.02)
    assert group.exists()
