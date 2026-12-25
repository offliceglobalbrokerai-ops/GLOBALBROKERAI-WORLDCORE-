import pytest

from worldcore.omega_platform import RuntimeEnvironment, detect_environment
from worldcore.omega_runtime import (
    OmegaRuntime,
    ResourceProfileName,
    RuntimeState,
    choose_resource_profile,
)


def environment(memory_gib: int | None, cpu: int = 4) -> RuntimeEnvironment:
    return RuntimeEnvironment(
        os_name="linux", os_release="test", architecture="x86_64",
        python_version="3.11", cpu_count=cpu,
        memory_total_bytes=None if memory_gib is None else memory_gib * 1024**3,
        memory_available_bytes=None, disk_total_bytes=None, disk_free_bytes=None,
        is_android=False, is_termux=False, container_hint=False,
    )


def test_detect_environment_reports_portable_host_fields():
    result = detect_environment()
    assert result.os_name
    assert result.architecture
    assert result.cpu_count >= 1
    assert result.python_version


@pytest.mark.parametrize(
    ("memory", "cpu", "expected"),
    [
        (2, 8, ResourceProfileName.MINIMUM),
        (6, 8, ResourceProfileName.STANDARD),
        (12, 4, ResourceProfileName.PERFORMANCE),
        (32, 16, ResourceProfileName.SERVER),
    ],
)
def test_resource_profile_adapts_to_host(memory, cpu, expected):
    assert choose_resource_profile(environment(memory, cpu)).name is expected


def test_unknown_memory_uses_conservative_profile():
    assert choose_resource_profile(environment(None, 2)).name is ResourceProfileName.STANDARD
    assert choose_resource_profile(environment(None, 16)).name is ResourceProfileName.STANDARD


def test_runtime_start_checks_existing_omega_authority_and_stop():
    runtime = OmegaRuntime(environment(4))
    class ControlPlane:
        def status(self):
            return {"authority": {"state": "enabled"}, "function_catalog": {"all_links_valid": True}}
    assert runtime.start(ControlPlane())["state"] == "ready"
    assert runtime.state is RuntimeState.READY
    assert runtime.stop()["state"] == "stopped"


def test_runtime_fails_closed_when_authority_is_not_enabled():
    runtime = OmegaRuntime(environment(4))
    class ControlPlane:
        def status(self):
            return {"authority": {"state": "disabled"}}
    with pytest.raises(RuntimeError):
        runtime.start(ControlPlane())
    assert runtime.state is RuntimeState.FAILED
    assert runtime.inspect()["last_error"] == "RuntimeError"


def test_runtime_rejects_missing_control_plane():
    runtime = OmegaRuntime(environment(4))
    with pytest.raises(TypeError):
        runtime.start(None)
