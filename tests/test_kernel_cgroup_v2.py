import os
import sys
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


@pytest.mark.skipif(os.name != "posix", reason="Linux cgroup v2 is POSIX-specific")
def test_cgroup_manager_accepts_delegated_controller_root(tmp_path):
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    assert manager.root == tmp_path.resolve()


def test_cgroup_group_name_rejects_noncanonical_identity():
    with pytest.raises(ValueError):
        CgroupV2Manager._group_name(" execution ")


def test_cgroup_manager_rejects_non_linux_platform(monkeypatch, tmp_path):
    monkeypatch.setattr("worldcore.kernel.cgroup_v2.sys.platform", "darwin")
    with pytest.raises(CgroupV2UnavailableError, match="Linux"):
        CgroupV2Manager(tmp_path)
