"""Persistence and concurrency regression tests for AI Orchestrator 005–008."""
from concurrent.futures import ThreadPoolExecutor

from worldcore.ai_orchestrator_batch_runtime import AIOrchestratorBatchRuntime


def test_records_and_event_history_survive_runtime_restart(tmp_path):
    database = tmp_path / "batch-persistence.sqlite3"
    first = AIOrchestratorBatchRuntime(str(database))
    created = first.execute(
        "ai_orchestrator.005.002",
        {"data": {"title": "persistent task"}},
        "tenant-persist",
    )
    record_id = created["result"]["record_id"]
    first.close()

    second = AIOrchestratorBatchRuntime(str(database))
    try:
        fetched = second.execute(
            "ai_orchestrator.005.003", {"record_id": record_id}, "tenant-persist"
        )
        assert fetched["result"]["record"]["payload"]["title"] == "persistent task"

        history = second.execute(
            "ai_orchestrator.005.018", {"record_id": record_id}, "tenant-persist"
        )
        assert history["result"]["status"] == "history"
        assert any(
            event["operation"] == "Příjem požadavků: založit úlohu"
            for event in history["result"]["events"]
        )
    finally:
        second.close()


def test_concurrent_creates_keep_unique_records_and_tenant_boundaries(tmp_path):
    runtime = AIOrchestratorBatchRuntime(str(tmp_path / "batch-concurrency.sqlite3"))
    try:
        def create(index):
            return runtime.execute(
                "ai_orchestrator.005.002",
                {"data": {"title": f"concurrent-{index}"}},
                "tenant-concurrent",
            )["result"]["record_id"]

        with ThreadPoolExecutor(max_workers=8) as pool:
            record_ids = list(pool.map(create, range(32)))

        assert len(record_ids) == 32
        assert len(set(record_ids)) == 32
        listed = runtime.execute(
            "ai_orchestrator.005.004", {"limit": 100}, "tenant-concurrent"
        )
        assert len(listed["result"]["records"]) == 32
        other_tenant = runtime.execute(
            "ai_orchestrator.005.004", {"limit": 100}, "tenant-other"
        )
        assert other_tenant["result"]["records"] == []
    finally:
        runtime.close()


def test_runtime_rejects_malformed_tenant_identifiers():
    runtime = AIOrchestratorBatchRuntime(":memory:")
    try:
        for tenant_id in ("", "   ", "x" * 129, None, 42):
            try:
                runtime.execute("ai_orchestrator.005.001", {"title": "test"}, tenant_id)
            except ValueError:
                continue
            raise AssertionError(f"invalid tenant identifier accepted: {tenant_id!r}")
    finally:
        runtime.close()
