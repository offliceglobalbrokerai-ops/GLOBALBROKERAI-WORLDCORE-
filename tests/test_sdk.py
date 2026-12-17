"""Tests for the public WORLDCORE developer SDK."""
from worldcore.kernel import Kernel
from worldcore.runtime import PluginRuntime
from worldcore.sdk import ModuleRegistration, WorldCoreModule, register_module


class SampleModule(WorldCoreModule):
    module_id = "sample"
    version = "1.2.0"

    def __init__(self) -> None:
        self.started = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.started = False


def test_sdk_registers_metadata_and_runtime_starts_module(tmp_path) -> None:
    kernel = Kernel(tmp_path / "sdk.sqlite3")
    entry = register_module(kernel, ModuleRegistration("sample", "1.2.0"))
    assert entry.module_id == "sample"
    kernel.enable_module("sample")
    kernel.grant_capability("sample", PluginRuntime.START_CAPABILITY)

    module = SampleModule()
    runtime = PluginRuntime(kernel)
    runtime.start(module)
    assert module.started
    assert runtime.stop("sample")
    assert not module.started


def test_sdk_registration_does_not_execute_module_code(tmp_path) -> None:
    kernel = Kernel(tmp_path / "sdk-inert.sqlite3")
    module = SampleModule()
    assert not module.started
    register_module(kernel, ModuleRegistration(module.module_id, module.version))
    assert not module.started
