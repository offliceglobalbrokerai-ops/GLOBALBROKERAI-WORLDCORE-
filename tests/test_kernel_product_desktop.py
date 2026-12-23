from worldcore.kernel_product.worker_metrics import (
    fetch_worker_runtime,
    request_worker_cancellation,
    set_worker_admission,
    worker_dashboard_metrics,
)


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
        "admission_state": "UNKNOWN",
        "worker_capacity": "NOT AVAILABLE",
        "sandbox_state": "UNVERIFIED",
    }

    live = worker_dashboard_metrics(
        {"counts": {"executions": 12}, "executions": []},
        {
            "connected": True,
            "sandbox_configured": True,
            "sandbox_verified": False,
            "worker_pool_accepting": False,
            "queue": {"queued": 3, "running": 2, "max_workers": 4},
        },
    )
    assert live["runtime_connection"] == "CONNECTED"
    assert live["recent_queued"] == "3"
    assert live["recent_running"] == "2"
    assert live["worker_capacity"] == "4"
    assert live["admission_state"] == "PAUSED"
    assert live["sandbox_state"] == "CONFIGURED / UNVERIFIED"


def test_worker_dashboard_metrics_handles_missing_database_snapshot():
    metrics = worker_dashboard_metrics(
        {"available": False, "counts": {}, "executions": []}
    )

    assert metrics["persisted_total"] == "0"
    assert metrics["recent_queued"] == "0"
    assert metrics["recent_running"] == "0"
    assert metrics["runtime_connection"] == "NOT CONNECTED"
    assert metrics["sandbox_state"] == "UNVERIFIED"


def test_fetch_worker_runtime_rejects_non_loopback_and_missing_session():
    assert fetch_worker_runtime("https://127.0.0.1:8765", "session") == {
        "connected": False, "reason": "loopback_url_required"
    }
    assert fetch_worker_runtime("http://example.com:8765", "session") == {
        "connected": False, "reason": "loopback_url_required"
    }
    assert fetch_worker_runtime("http://127.0.0.1:8765", "") == {
        "connected": False, "reason": "missing_session"
    }


def test_fetch_worker_runtime_sanitizes_authenticated_loopback_response(monkeypatch):
    import json
    from worldcore.kernel_product import worker_metrics

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return json.dumps({
                "runtime_connected": True,
                "worker_pool_open": True,
                "worker_pool_accepting": False,
                "sandbox_configured": True,
                "sandbox_verified": False,
                "queue": {
                    "pending": 5,
                    "queued": 3,
                    "running": 2,
                    "max_workers": 4,
                    "tenant": "must-not-leak",
                    "api_token": "must-not-leak",
                },
                "other_tenant_data": "must-not-leak",
            }).encode("utf-8")

    captured = {}
    class FakeOpener:
        def open(self, request, timeout):
            captured["url"] = request.full_url
            captured["authorization"] = request.get_header("Authorization")
            captured["timeout"] = timeout
            return FakeResponse()

    def fake_build_opener(handler):
        captured["redirect_handler"] = type(handler).__name__
        return FakeOpener()

    monkeypatch.setattr(worker_metrics, "build_opener", fake_build_opener)
    result = fetch_worker_runtime("http://127.0.0.1:8765", "live-session")

    assert captured == {
        "url": "http://127.0.0.1:8765/api/kernel/workers/runtime",
        "authorization": "Bearer live-session",
        "timeout": 1.5,
        "redirect_handler": "RejectRedirects",
    }
    assert result == {
        "connected": True,
        "worker_pool_open": True,
        "worker_pool_accepting": False,
        "sandbox_configured": True,
        "sandbox_verified": False,
        "queue": {"pending": 5, "queued": 3, "running": 2, "max_workers": 4},
    }



def test_request_worker_cancellation_uses_authenticated_loopback_post(monkeypatch):
    import json
    from worldcore.kernel_product import worker_metrics

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return json.dumps({
                "execution_id": "exec-123",
                "status": "cancellation_requested",
            }).encode("utf-8")

    captured = {}

    class FakeOpener:
        def open(self, request, timeout):
            captured["url"] = request.full_url
            captured["authorization"] = request.get_header("Authorization")
            captured["method"] = request.get_method()
            captured["timeout"] = timeout
            return FakeResponse()

    def fake_build_opener(handler):
        captured["redirect_handler"] = type(handler).__name__
        return FakeOpener()

    monkeypatch.setattr(worker_metrics, "build_opener", fake_build_opener)
    result = request_worker_cancellation(
        "http://127.0.0.1:8765", "live-session", "exec-123"
    )

    assert result == {"requested": True, "status": "cancellation_requested"}
    assert captured == {
        "url": "http://127.0.0.1:8765/api/kernel/workers/exec-123/cancel",
        "authorization": "Bearer live-session",
        "method": "POST",
        "timeout": 3.0,
        "redirect_handler": "RejectRedirects",
    }


def test_request_worker_cancellation_rejects_remote_urls_and_missing_identity():
    assert request_worker_cancellation(
        "https://127.0.0.1:8765", "session", "execution-1"
    ) == {"requested": False, "reason": "loopback_url_required"}
    assert request_worker_cancellation(
        "http://example.com:8765", "session", "execution-1"
    ) == {"requested": False, "reason": "loopback_url_required"}
    assert request_worker_cancellation(
        "http://127.0.0.1:8765", "", "execution-1"
    ) == {"requested": False, "reason": "missing_session"}


def test_request_worker_cancellation_reports_server_authorization_failure(monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError
    from worldcore.kernel_product import worker_metrics

    class FakeOpener:
        def open(self, _request, timeout):
            raise HTTPError(
                "http://127.0.0.1:8765/api/kernel/workers/execution-1/cancel",
                403,
                "Forbidden",
                {},
                BytesIO(b""),
            )

    monkeypatch.setattr(
        worker_metrics, "build_opener", lambda _handler: FakeOpener()
    )
    assert request_worker_cancellation(
        "http://127.0.0.1:8765", "session", "execution-1"
    ) == {"requested": False, "reason": "http_403"}



def test_set_worker_admission_uses_authenticated_owner_api(monkeypatch):
    import json
    from worldcore.kernel_product import worker_metrics

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size=-1):
            return json.dumps({
                "accepting": False,
                "status": "paused",
                "existing_work_affected": False,
            }).encode("utf-8")

    captured = {}

    class FakeOpener:
        def open(self, request, timeout):
            captured["url"] = request.full_url
            captured["authorization"] = request.get_header("Authorization")
            captured["method"] = request.get_method()
            captured["body"] = request.data
            captured["timeout"] = timeout
            return FakeResponse()

    def fake_build_opener(handler):
        captured["redirect_handler"] = type(handler).__name__
        return FakeOpener()

    monkeypatch.setattr(worker_metrics, "build_opener", fake_build_opener)
    result = set_worker_admission(
        "http://127.0.0.1:8765", "owner-session", False
    )

    assert result == {"updated": True, "status": "paused"}
    assert json.loads(captured["body"]) == {"accepting": False}
    assert captured["url"] == "http://127.0.0.1:8765/api/kernel/workers/admission"
    assert captured["authorization"] == "Bearer owner-session"
    assert captured["method"] == "PUT"
    assert captured["timeout"] == 3.0
    assert captured["redirect_handler"] == "RejectRedirects"


def test_set_worker_admission_rejects_non_loopback_and_missing_session():
    assert set_worker_admission(
        "https://127.0.0.1:8765", "session", False
    ) == {"updated": False, "reason": "loopback_url_required"}
    assert set_worker_admission(
        "http://example.com:8765", "session", False
    ) == {"updated": False, "reason": "loopback_url_required"}
    assert set_worker_admission(
        "http://127.0.0.1:8765", "", False
    ) == {"updated": False, "reason": "missing_session"}
