import pytest
from fastapi.testclient import TestClient

from worldcore.kernel_product import server
from worldcore.kernel_product.authorization import Principal

app = server.app

client = TestClient(app)
TOKEN = "local-development-token-" + "x" * 32


def _auth(monkeypatch, **settings):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", TOKEN)
    for key, value in settings.items():
        monkeypatch.setenv(f"WORLDCORE_KERNEL_API_{key.upper()}", value)


def test_kernel_product_status_api_requires_configured_token(monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_API_TOKEN", raising=False)
    response = client.get("/api/kernel/status")
    assert response.status_code == 503
    assert response.json()["detail"] == "Local API authentication is not configured."


@pytest.mark.parametrize("configured", ["short", ""])
def test_kernel_product_status_api_rejects_weak_or_missing_configuration(
    monkeypatch, configured
):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", configured)
    response = client.get(
        "/api/kernel/status", headers={"Authorization": "Bearer any-token"}
    )
    assert response.status_code == 503


def test_kernel_product_status_api_requires_bearer_header(monkeypatch):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", "a" * 48)
    response = client.get("/api/kernel/status")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_kernel_product_status_api_rejects_wrong_token(monkeypatch):
    monkeypatch.setenv("WORLDCORE_KERNEL_API_TOKEN", "a" * 48)
    response = client.get(
        "/api/kernel/status", headers={"Authorization": "Bearer " + "b" * 48}
    )
    assert response.status_code == 401


def test_kernel_product_status_api_accepts_configured_viewer(monkeypatch):
    _auth(monkeypatch, actor_id="local-viewer", role="viewer")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["product"] == "GLOBALBROKERAI Kernel Core"
    assert payload["execution_enabled"] is False
    assert payload["sandbox_verified"] is False
    assert payload["components_expected"] == 8
    assert payload["database"]["modules"] is None


def test_kernel_product_status_api_rejects_invalid_role_configuration(monkeypatch):
    _auth(monkeypatch, actor_id="misconfigured", role="root")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "Local API actor configuration is invalid."


def test_kernel_product_status_api_rejects_invalid_actor_configuration(monkeypatch):
    _auth(monkeypatch, actor_id=" ", role="viewer")
    response = client.get(
        "/api/kernel/status", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert response.status_code == 503


def test_kernel_product_health_endpoint_stays_minimal_and_public(monkeypatch):
    monkeypatch.delenv("WORLDCORE_KERNEL_API_TOKEN", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "product": "GLOBALBROKERAI Kernel Core",
    }


def test_kernel_status_accepts_individual_identity_session(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    from worldcore.kernel_product.identity import IdentityStore
    from worldcore.kernel_product import server

    store = IdentityStore(tmp_path / 'identity.sqlite3', encryption_key=Fernet.generate_key().decode())
    store.register('status-user@example.com', 'a sufficiently long password')
    token = store.login('status-user@example.com', 'a sufficiently long password')['access_token']
    monkeypatch.setattr(server, '_identity', store)
    monkeypatch.delenv('WORLDCORE_KERNEL_API_TOKEN', raising=False)
    response = TestClient(server.app).get(
        '/api/kernel/status', headers={'Authorization': 'Bearer ' + token}
    )
    assert response.status_code == 200


def test_worker_cancel_api_requires_tenant_module_grant_and_audit(monkeypatch):
    class FakePool:
        def __init__(self):
            self.cancelled = []

        def task_context(self, execution_id):
            return {
                "execution_id": execution_id,
                "tenant_id": "tenant-a",
                "module_id": "module.alpha",
                "state": "running",
            }

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            self.cancelled.append((execution_id, tenant_id))
            return True

        def tenant_snapshot(self, tenant_id):
            return {"pending": 1 if tenant_id == "tenant-a" else 0}

    pool = FakePool()
    events = []
    monkeypatch.setattr(server, "_worker_pool", pool)
    monkeypatch.setattr(server._identity, "can_access_module", lambda *args: True)
    monkeypatch.setattr(
        server._identity,
        "record_security_event",
        lambda token, action, detail: events.append((token, action, detail)),
    )
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="operator-a", role="operator", tenant_id="tenant-a"
    )
    try:
        response = client.post(
            "/api/kernel/workers/execution-a/cancel",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "cancellation_requested"
        assert pool.cancelled == [("execution-a", "tenant-a")]
        assert events[0][1] == "kernel.worker.cancel_requested"
        assert events[0][2]["module_id"] == "module.alpha"
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)


def test_worker_cancel_api_hides_other_tenant_and_denies_missing_module_grant(monkeypatch):
    class FakePool:
        def __init__(self, tenant_id):
            self.tenant_id = tenant_id
            self.cancel_calls = 0

        def task_context(self, execution_id):
            return {
                "execution_id": execution_id,
                "tenant_id": self.tenant_id,
                "module_id": "module.alpha",
                "state": "queued",
            }

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            self.cancel_calls += 1
            return True

        def tenant_snapshot(self, tenant_id):
            return {"pending": 0}

    events = []
    monkeypatch.setattr(server._identity, "record_security_event",
                        lambda *args: events.append(args))
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="operator-a", role="operator", tenant_id="tenant-a"
    )
    try:
        other_tenant_pool = FakePool("tenant-b")
        monkeypatch.setattr(server, "_worker_pool", other_tenant_pool)
        response = client.post(
            "/api/kernel/workers/secret-execution/cancel",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 404
        assert other_tenant_pool.cancel_calls == 0
        assert events == []

        own_tenant_pool = FakePool("tenant-a")
        monkeypatch.setattr(server, "_worker_pool", own_tenant_pool)
        monkeypatch.setattr(server._identity, "can_access_module", lambda *args: False)
        response = client.post(
            "/api/kernel/workers/own-execution/cancel",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 403
        assert own_tenant_pool.cancel_calls == 0
        assert events == []
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)


def test_worker_queue_api_returns_only_current_tenant_snapshot(monkeypatch):
    class FakePool:
        def tenant_snapshot(self, tenant_id):
            return {"pending": 2, "queued": 1, "running": 1, "tenant": tenant_id}

        def task_context(self, execution_id):
            return None

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            return False

    monkeypatch.setattr(server, "_worker_pool", FakePool())
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="viewer-a", role="viewer", tenant_id="tenant-a"
    )
    try:
        response = client.get(
            "/api/kernel/workers/queue",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 200
        assert response.json() == {
            "pending": 2, "queued": 1, "running": 1, "tenant": "tenant-a"
        }
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)


def test_worker_cancel_api_rejects_completed_execution_before_audit(monkeypatch):
    class CompletedPool:
        def task_context(self, execution_id):
            return {
                "execution_id": execution_id,
                "tenant_id": "tenant-a",
                "module_id": "module.alpha",
                "state": "completed",
            }

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            raise AssertionError("completed tasks must not reach cancellation")

        def tenant_snapshot(self, tenant_id):
            return {"pending": 0}

    events = []
    monkeypatch.setattr(server, "_worker_pool", CompletedPool())
    monkeypatch.setattr(server._identity, "can_access_module", lambda *args: True)
    monkeypatch.setattr(
        server._identity,
        "record_security_event",
        lambda *args: events.append(args),
    )
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="operator-a", role="operator", tenant_id="tenant-a"
    )
    try:
        response = client.post(
            "/api/kernel/workers/completed-execution/cancel",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 409
        assert events == []
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)


def test_server_shutdown_closes_only_its_owned_worker_runtime(monkeypatch):
    class FakePool:
        def task_context(self, execution_id):
            return None

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            return False

        def tenant_snapshot(self, tenant_id):
            return {"pending": 0}

    class FakeRuntime:
        def __init__(self):
            self.pool = FakePool()
            self.closed = False

        def shutdown(self, *, wait, cancel_pending):
            self.closed = (wait is True and cancel_pending is True)

    runtime = FakeRuntime()
    server.configure_worker_runtime(runtime)
    try:
        assert server._worker_pool is runtime.pool
        server.shutdown_worker_runtime()
        assert runtime.closed is True
        assert server._worker_pool is None
        assert server._worker_runtime is None
    finally:
        server.configure_worker_pool(None)


def test_worker_runtime_api_reports_only_current_tenant_operational_state(monkeypatch):
    class FakePool:
        def task_context(self, execution_id):
            return None

        def cancel_for_tenant(self, execution_id, *, tenant_id):
            return False

        def tenant_snapshot(self, tenant_id):
            return {
                "pending": 1,
                "queued": 1,
                "running": 0,
                "max_workers": 4,
                "max_pending": 16,
                "max_pending_per_tenant": 8,
                "closed": False,
                "accepting": True,
                "bounded": True,
                "counts_consistent": False,
            }

    class FakeSupervisor:
        enabled = True

    class FakeGateway:
        supervisor = FakeSupervisor()

    class FakeRuntime:
        pool = FakePool()
        gateway = FakeGateway()

    server.configure_worker_runtime(FakeRuntime())
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="viewer-a", role="viewer", tenant_id="tenant-a"
    )
    try:
        response = client.get(
            "/api/kernel/workers/runtime",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["runtime_connected"] is True
        assert payload["worker_pool_open"] is True
        assert payload["worker_pool_accepting"] is True
        assert payload["worker_admission_control"] is True
        assert payload["sandbox_configured"] is True
        assert payload["sandbox_verified"] is False
        assert payload["public_execution_submission"] is False
        assert payload["administrative_worker_controls"] is False
        assert payload["queue"]["pending"] == 1
        assert "tenant_pending" not in payload["queue"]
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)
        server.configure_worker_pool(None)
        server._worker_runtime = None



def test_worker_admission_api_requires_owner_and_records_audit(monkeypatch):
    class FakePool:
        def __init__(self):
            self.accepting = True

        def set_accepting(self, accepting, *, tenant_id):
            self.accepting = accepting
            self.tenant_id = tenant_id

    pool = FakePool()
    events = []
    monkeypatch.setattr(server, "_worker_pool", pool)
    monkeypatch.setattr(
        server._identity,
        "record_security_event",
        lambda token, action, detail: events.append((token, action, detail)),
    )
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="owner-a", role="owner", tenant_id="tenant-a"
    )
    try:
        response = client.put(
            "/api/kernel/workers/admission",
            json={"accepting": False},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert response.status_code == 200
        assert response.json() == {
            "accepting": False,
            "status": "paused",
            "existing_work_affected": False,
        }
        assert pool.accepting is False
        assert pool.tenant_id == "tenant-a"
        assert events == [(
            TOKEN,
            "kernel.worker.admission_changed",
            {"tenant_id": "tenant-a", "accepting": False},
        )]
        resumed = client.put(
            "/api/kernel/workers/admission",
            json={"accepting": True},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "accepting"
        assert pool.accepting is True
        assert events[-1][2] == {"tenant_id": "tenant-a", "accepting": True}
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)
        monkeypatch.setattr(server, "_worker_pool", None)


def test_worker_admission_api_denies_non_owner_and_fails_closed_on_audit(monkeypatch):
    class FakePool:
        def __init__(self):
            self.accepting = True

        def set_accepting(self, accepting, *, tenant_id):
            self.accepting = accepting
            self.tenant_id = tenant_id

    pool = FakePool()
    monkeypatch.setattr(server, "_worker_pool", pool)
    app.dependency_overrides[server.identity_principal] = lambda: Principal(
        actor_id="operator-a", role="operator", tenant_id="tenant-a"
    )
    try:
        denied = client.put(
            "/api/kernel/workers/admission",
            json={"accepting": False},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert denied.status_code == 403
        assert pool.accepting is True

        app.dependency_overrides[server.identity_principal] = lambda: Principal(
            actor_id="owner-a", role="owner", tenant_id="tenant-a"
        )

        def fail_audit(*_args):
            raise server.IdentityError("audit unavailable")

        monkeypatch.setattr(server._identity, "record_security_event", fail_audit)
        unavailable = client.put(
            "/api/kernel/workers/admission",
            json={"accepting": False},
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
        assert unavailable.status_code == 503
        assert pool.accepting is True
    finally:
        app.dependency_overrides.pop(server.identity_principal, None)
        monkeypatch.setattr(server, "_worker_pool", None)
