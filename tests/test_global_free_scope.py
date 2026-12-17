"""Regression tests for the boundary between local Free Core and tenant data."""

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.app import create_app
from worldcore.database import TaskStore
from worldcore.pico.analytics import MetricSeries


def test_global_task_api_cannot_read_or_execute_tenant_tasks(tmp_path):
    app = create_app(tmp_path / "scope.sqlite3", AIOrchestrator())
    client = TestClient(app)
    tenant_task = app.state.task_store.create_task(
        prompt="tenant secret", provider="missing", model="private",
        tenant_id="org-private",
    )
    free_task = app.state.task_store.create_task(
        prompt="local free task", provider="missing", model="local",
    )

    listed = client.get("/tasks")
    assert listed.status_code == 200
    ids = {item["task_id"] for item in listed.json()["tasks"]}
    assert free_task["task_id"] in ids
    assert tenant_task["task_id"] not in ids

    assert client.get(f"/tasks/{tenant_task['task_id']}").status_code == 404
    assert client.post(f"/tasks/{tenant_task['task_id']}/run").status_code == 404


def test_global_task_worker_claims_only_free_core_tasks(tmp_path):
    store = TaskStore(tmp_path / "worker-scope.sqlite3")
    tenant_task = store.create_task(
        prompt="tenant", provider="local", model="test", tenant_id="org-a",
    )

    assert store.claim_task() is None
    assert store.get_task(tenant_task["task_id"]) is None
    assert store.get_task(tenant_task["task_id"], tenant_id="org-a") is not None


def test_global_pico_api_reads_and_deletes_only_free_core_observations(tmp_path):
    app = create_app(tmp_path / "pico-scope.sqlite3")
    client = TestClient(app)
    store = app.state.pico_store
    store.record_series(MetricSeries("shared.metric", "free", (1.0,)))
    store.record_series(
        MetricSeries("shared.metric", "tenant", (99.0,)), tenant_id="org-a"
    )
    store.record_series(
        MetricSeries("tenant.only", "tenant", (77.0,)), tenant_id="org-a"
    )

    metrics = client.get("/pico/metrics").json()["metrics"]
    by_id = {item["metric_id"]: item for item in metrics}
    assert by_id["shared.metric"]["observation_count"] == 1
    assert "tenant.only" not in by_id

    observations = client.get("/pico/metrics/shared.metric").json()["observations"]
    assert [item["value"] for item in observations] == [1.0]

    deleted = client.delete("/pico/metrics/shared.metric")
    assert deleted.status_code == 200
    assert deleted.json()["deleted_observations"] == 1
    assert [item["value"] for item in store.list_observations(
        "shared.metric", tenant_id="org-a"
    )] == [99.0]
    assert [item["value"] for item in store.list_observations(
        "tenant.only", tenant_id="org-a"
    )] == [77.0]
