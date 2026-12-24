"""Crash-recovery tests for execution-scoped cgroup cleanup."""
from __future__ import annotations

from pathlib import Path

import pytest

from worldcore.kernel.cgroup_v2 import CgroupV2Limits, CgroupV2Manager
from worldcore.plugins.sandbox import PluginProcessSupervisor


def test_recover_orphaned_execution_targets_only_its_deterministic_group(
    tmp_path: Path, monkeypatch
):
    manager = CgroupV2Manager.__new__(CgroupV2Manager)
    manager.root = tmp_path
    execution_id = "crashed-execution-1"
    group = tmp_path / manager._group_name(execution_id)
    group.mkdir()
    removed = []

    monkeypatch.setattr(manager, "terminate_and_remove", lambda target: removed.append(target))

    assert manager.recover_orphaned_execution(execution_id) is True
    assert removed == [group]
    assert manager.recover_orphaned_execution("missing-execution") is False


def test_recover_orphaned_execution_does_not_touch_another_execution_group(
    tmp_path: Path, monkeypatch
):
    manager = CgroupV2Manager.__new__(CgroupV2Manager)
    manager.root = tmp_path
    requested = "execution-a"
    other_group = tmp_path / manager._group_name("execution-b")
    other_group.mkdir()
    removed = []

    monkeypatch.setattr(manager, "terminate_and_remove", lambda target: removed.append(target))

    assert manager.recover_orphaned_execution(requested) is False
    assert other_group.exists()
    assert removed == []


def test_process_supervisor_reports_cgroup_recovery_and_unsupported_mode():
    class RecoveryManager:
        def __init__(self):
            self.seen = []

        def create(self, execution_id, limits):
            raise AssertionError("recovery test must not create cgroups")

        def terminate_and_remove(self, group):
            raise AssertionError("recovery test must use the exact execution ID")

        def recover_orphaned_execution(self, execution_id):
            self.seen.append(execution_id)
            return execution_id == "orphan-a"

    manager = RecoveryManager()
    supervisor = PluginProcessSupervisor(
        ["sandbox-launcher"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(),
    )

    assert supervisor.recover_orphaned_executions(["orphan-a", "orphan-b"]) == {
        "cgroups_terminated_and_removed": 1,
        "cgroups_not_found": 1,
    }
    assert manager.seen == ["orphan-a", "orphan-b"]

    without_cgroups = PluginProcessSupervisor(["sandbox-launcher"])
    assert without_cgroups.recover_orphaned_executions(["orphan-a"]) is None


def test_recovery_rejects_symlink_from_one_execution_to_another(
    tmp_path: Path, monkeypatch
):
    manager = CgroupV2Manager.__new__(CgroupV2Manager)
    manager.root = tmp_path
    requested = "execution-a"
    other_group = tmp_path / manager._group_name("execution-b")
    other_group.mkdir()
    requested_path = tmp_path / manager._group_name(requested)
    requested_path.symlink_to(other_group, target_is_directory=True)
    removed = []

    monkeypatch.setattr(manager, "terminate_and_remove", lambda target: removed.append(target))

    with pytest.raises(ValueError, match="symbolic link|managed identity"):
        manager.recover_orphaned_execution(requested)
    assert other_group.exists()
    assert removed == []


def test_cgroup_validation_rejects_noncanonical_group_names(tmp_path: Path):
    manager = CgroupV2Manager.__new__(CgroupV2Manager)
    manager.root = tmp_path
    invalid_group = tmp_path / "worldcore-not-a-digest"
    invalid_group.mkdir()

    with pytest.raises(ValueError, match="managed execution cgroup namespace"):
        manager._validate_group(invalid_group)
