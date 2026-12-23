"""Regression tests for forced cleanup of populated execution cgroups."""
import os
import sys
from pathlib import Path

import pytest

from worldcore.kernel.cgroup_v2 import CgroupV2Manager
from worldcore.plugins.sandbox import PluginProcessSupervisor


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="cgroup v2 is Linux-only")
def test_cgroup_kill_waits_for_populated_state_to_clear(tmp_path):
    (tmp_path / "cgroup.controllers").write_text("cpu memory pids")
    manager = CgroupV2Manager(tmp_path)
    group = tmp_path / "worldcore-test"
    group.mkdir()
    (group / "cgroup.kill").write_text("")
    (group / "cgroup.events").write_text("populated 0\nfrozen 0\n")

    manager.kill(group)

    assert (group / "cgroup.kill").read_text() == "1"


def test_sandbox_kills_remaining_cgroup_processes_before_retrying_remove(tmp_path):
    class FakeCgroupManager:
        def __init__(self):
            self.removals = 0
            self.kills = []

        def create(self, execution_id, limits):
            return tmp_path / "worldcore-test"

        def remove(self, group):
            self.removals += 1
            if self.removals == 1:
                raise RuntimeError("group remains populated")

        def kill(self, group):
            self.kills.append(group)

    (tmp_path / "main.py").write_text("# package entrypoint")
    manager = FakeCgroupManager()
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=__import__(
            "worldcore.kernel.cgroup_v2", fromlist=["CgroupV2Limits"]
        ).CgroupV2Limits(),
    )

    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=tmp_path,
        entrypoint="main.py",
        payload={},
        execution_id="cgroup-descendant-cleanup",
    )

    assert result.output == {}
    assert manager.kills == [tmp_path / "worldcore-test"]
    assert manager.removals == 2
