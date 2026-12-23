"""Per-execution memory requests are enforced by delegated cgroup limits."""
import sys

from worldcore.kernel.cgroup_v2 import CgroupV2Limits
from worldcore.plugins.sandbox import PluginProcessSupervisor


class RecordingCgroupManager:
    def __init__(self, group_path):
        self.group_path = group_path
        self.created_limits = None

    def create(self, execution_id, limits):
        self.created_limits = limits
        return self.group_path

    def remove(self, group):
        assert group == self.group_path


def test_supervisor_caps_cgroup_memory_to_execution_request(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "main.py").write_text("pass", encoding="utf-8")
    group = tmp_path / "cgroup"
    manager = RecordingCgroupManager(group)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(memory_max_bytes=256 * 1024 * 1024),
    )

    result = supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=package,
        entrypoint="main.py",
        payload={},
        execution_id="execution.memory.cap",
        memory_limit_mb=64,
    )

    assert result.output == {}
    assert manager.created_limits.memory_max_bytes == 64 * 1024 * 1024


def test_supervisor_never_raises_cgroup_memory_above_operator_ceiling(tmp_path):
    package = tmp_path / "package"
    package.mkdir()
    (package / "main.py").write_text("pass", encoding="utf-8")
    group = tmp_path / "cgroup"
    manager = RecordingCgroupManager(group)
    supervisor = PluginProcessSupervisor(
        [sys.executable, "-c", "print('{}')", "{cgroup_path}"],
        cgroup_manager=manager,
        cgroup_limits=CgroupV2Limits(memory_max_bytes=32 * 1024 * 1024),
    )

    supervisor.execute(
        plugin_id="sample.plugin",
        version="1.0.0",
        package_root=package,
        entrypoint="main.py",
        payload={},
        execution_id="execution.memory.ceiling",
        memory_limit_mb=512,
    )

    assert manager.created_limits.memory_max_bytes == 32 * 1024 * 1024
