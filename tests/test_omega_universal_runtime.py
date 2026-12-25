import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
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


def test_runtime_start_checks_authority_without_full_status_scan():
    from types import SimpleNamespace

    runtime = OmegaRuntime(environment(4))

    class Registry:
        def get(self, module_id):
            assert module_id == "omega"
            return SimpleNamespace(state=SimpleNamespace(value="enabled"))

    class ControlPlane:
        module_id = "omega"
        kernel = SimpleNamespace(registry=Registry())

        def status(self):
            raise AssertionError("full diagnostics must not run during startup")

    result = runtime.start(ControlPlane())
    assert result["state"] == "ready"
    assert result["diagnostics"] == "deferred_until_requested"
    assert runtime.state is RuntimeState.READY
    assert runtime.stop()["state"] == "stopped"


def test_runtime_fails_closed_when_authority_is_not_enabled():
    from types import SimpleNamespace

    runtime = OmegaRuntime(environment(4))

    class Registry:
        def get(self, module_id):
            return SimpleNamespace(state=SimpleNamespace(value="disabled"))

    class ControlPlane:
        module_id = "omega"
        kernel = SimpleNamespace(registry=Registry())

    with pytest.raises(RuntimeError):
        runtime.start(ControlPlane())
    assert runtime.state is RuntimeState.FAILED
    assert runtime.inspect()["last_error"] == "RuntimeError"


def test_runtime_rejects_missing_control_plane():
    runtime = OmegaRuntime(environment(4))
    with pytest.raises(TypeError):
        runtime.start(None)



def test_api_initializes_and_exposes_adaptive_runtime(tmp_path):
    app = create_app(database_path=tmp_path / "omega-runtime.db")
    response = TestClient(app).get("/omega/runtime")
    assert response.status_code == 200
    payload = response.json()
    assert payload["runtime"] == "omega-universal-runtime"
    assert payload["state"] == "ready"
    assert payload["production_ready"] is False
    assert payload["environment"]["cpu_count"] >= 1
    assert payload["resource_profile"]["max_workers"] >= 1
