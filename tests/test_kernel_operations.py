from fastapi.testclient import TestClient
import pytest

from worldcore.kernel import Kernel
from worldcore.app import create_app


def test_kernel_config_persists_across_restart(tmp_path):
    database = tmp_path / "kernel-config.sqlite3"
    first = Kernel(database)
    saved = first.config.set("runtime.max_workers", 4)
    assert saved["value"] == 4

    second = Kernel(database)
    assert second.config.get("runtime.max_workers")["value"] == 4
    assert second.config.delete("runtime.max_workers") is True
    assert second.config.get("runtime.max_workers") is None


@pytest.mark.parametrize("key", ["api_token", "database.password", "private_key"])
def test_kernel_config_rejects_secret_keys(tmp_path, key):
    kernel = Kernel(tmp_path / "kernel-config-secrets.sqlite3")
    with pytest.raises(ValueError):
        kernel.config.set(key, "not-a-real-secret")


@pytest.mark.parametrize("value", [
    {"api_token": "placeholder"},
    {"nested": {"password": "placeholder"}},
    "Bearer example-token",
    "ghp_example",
    float("nan"),
])
def test_kernel_config_rejects_secret_like_or_non_finite_values(tmp_path, value):
    kernel = Kernel(tmp_path / "kernel-config-values.sqlite3")
    with pytest.raises(ValueError):
        kernel.config.set("runtime.options", value)


def test_kernel_health_reports_storage_and_dependency_state(tmp_path):
    kernel = Kernel(tmp_path / "kernel-health.sqlite3")
    report = kernel.health.report()
    assert report["status"] == "healthy"
    assert report["checks"]["sqlite"]["integrity"] == "ok"
    assert report["checks"]["module_dependencies"]["ok"] is True
    assert report["checks"]["execution"]["mode"] == "metadata_only"


def test_capability_identifiers_are_bounded_and_strict(tmp_path):
    kernel = Kernel(tmp_path / "kernel-capability-validation.sqlite3")
    kernel.register_module("sample.module", "1.0.0")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "Storage.Read")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "bad capability")
    with pytest.raises(ValueError):
        kernel.grant_capability("sample.module", "x" * 129)


def test_kernel_config_and_health_api(tmp_path):
    client = TestClient(create_app(tmp_path / "kernel-api-ops.sqlite3"))
    health = client.get("/kernel/health")
    assert health.status_code == 200
    assert health.json()["checks"]["sqlite"]["ok"] is True

    saved = client.put("/kernel/config/runtime.workers", json={"value": 3})
    assert saved.status_code == 200
    assert saved.json()["value"] == 3
    assert client.get("/kernel/config").json()["settings"][0]["key"] == "runtime.workers"

    rejected = client.put("/kernel/config/runtime.api_token", json={"value": "example"})
    assert rejected.status_code == 422
    assert client.delete("/kernel/config/runtime.workers").json()["deleted"] is True
