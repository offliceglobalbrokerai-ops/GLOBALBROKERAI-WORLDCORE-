from worldcore.kernel_product.worker_metrics import worker_dashboard_metrics


def test_worker_dashboard_metrics_distinguish_persisted_records_from_live_runtime():
    metrics = worker_dashboard_metrics(
        {
            "available": True,
            "counts": {"executions": 12},
            "executions": [
                {"status": "queued"},
                {"status": "running"},
                {"status": "failed"},
                {"status": "interrupted"},
                {"status": "succeeded"},
            ],
        }
    )

    assert metrics == {
        "persisted_total": "12",
        "recent_queued": "1",
        "recent_running": "1",
        "recent_failed": "2",
        "runtime_connection": "NOT CONNECTED",
        "worker_capacity": "NOT AVAILABLE",
        "sandbox_state": "UNVERIFIED",
    }


def test_worker_dashboard_metrics_handles_missing_database_snapshot():
    metrics = worker_dashboard_metrics(
        {"available": False, "counts": {}, "executions": []}
    )

    assert metrics["persisted_total"] == "0"
    assert metrics["recent_queued"] == "0"
    assert metrics["recent_running"] == "0"
    assert metrics["runtime_connection"] == "NOT CONNECTED"
    assert metrics["sandbox_state"] == "UNVERIFIED"
