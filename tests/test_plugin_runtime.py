"""Tests for the controlled WORLDCORE in-process plugin runtime."""

from dataclasses import dataclass, field

import pytest

from worldcore.kernel import Kernel
from worldcore.runtime import PluginRuntime


@dataclass
class ExampleRuntimeModule:
    module_id: str
    version: str = "1.0.0"
    calls: list[str] = field(default_factory=list)

    def start(self) -> None:
        self.calls.append("start")

    def stop(self) -> None:
        self.calls.append("stop")


def configured_kernel(tmp_path, module_id: str = "example") -> Kernel:
    kernel = Kernel(tmp_path / "runtime.sqlite3")
    kernel.register_module(module_id, "1.0.0")
    kernel.enable_module(module_id)
    kernel.grant_capability(module_id, PluginRuntime.START_CAPABILITY)
    return kernel


def test_runtime_starts_and_stops_authorized_enabled_module(tmp_path) -> None:
    runtime = PluginRuntime(configured_kernel(tmp_path))
    module = ExampleRuntimeModule("example")
    runtime.start(module)
    assert module.calls == ["start"]
    assert runtime.is_running("example")
    assert runtime.list_running() == ("example",)
    assert runtime.stop("example")
    assert module.calls == ["start", "stop"]
    assert not runtime.is_running("example")
    assert not runtime.stop("example")


def test_runtime_rejects_module_without_start_capability(tmp_path) -> None:
    kernel = Kernel(tmp_path / "runtime.sqlite3")
    kernel.register_module("example", "1.0.0")
    kernel.enable_module("example")
    runtime = PluginRuntime(kernel)
    with pytest.raises(PermissionError, match="capability not granted"):
        runtime.start(ExampleRuntimeModule("example"))
    assert runtime.list_running() == ()


def test_runtime_rejects_disabled_unregistered_and_version_mismatch(tmp_path) -> None:
    kernel = Kernel(tmp_path / "runtime.sqlite3")
    kernel.register_module("disabled", "1.0.0")
    kernel.register_module("enabled", "1.0.0")
    kernel.enable_module("enabled")
    kernel.grant_capability("enabled", PluginRuntime.START_CAPABILITY)
    runtime = PluginRuntime(kernel)
    with pytest.raises(RuntimeError, match="not enabled"):
        runtime.start(ExampleRuntimeModule("disabled"))
    with pytest.raises(KeyError, match="not registered"):
        runtime.start(ExampleRuntimeModule("missing"))
    with pytest.raises(ValueError, match="version mismatch"):
        runtime.start(ExampleRuntimeModule("enabled", version="2.0.0"))


def test_runtime_does_not_track_module_when_start_fails(tmp_path) -> None:
    kernel = configured_kernel(tmp_path)

    class FailingModule(ExampleRuntimeModule):
        def start(self) -> None:
            raise RuntimeError("startup failed")

    runtime = PluginRuntime(kernel)
    with pytest.raises(RuntimeError, match="startup failed"):
        runtime.start(FailingModule("example"))
    assert not runtime.is_running("example")


def test_stop_all_uses_reverse_start_order_and_continues_after_failure(tmp_path) -> None:
    kernel = Kernel(tmp_path / "runtime.sqlite3")
    runtime = PluginRuntime(kernel)
    modules = [ExampleRuntimeModule(f"module_{index}") for index in range(3)]
    for module in modules:
        kernel.register_module(module.module_id, module.version)
        kernel.enable_module(module.module_id)
        kernel.grant_capability(module.module_id, PluginRuntime.START_CAPABILITY)
        runtime.start(module)

    def fail_stop() -> None:
        raise RuntimeError("stop failed")

    modules[1].stop = fail_stop
    failures = runtime.stop_all()
    assert list(failures) == ["module_1"]
    assert modules[2].calls == ["start", "stop"]
    assert modules[0].calls == ["start", "stop"]
    assert runtime.list_running() == ("module_1",)
