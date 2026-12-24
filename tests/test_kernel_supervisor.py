"""Durable worker supervisor and conservative recovery tests."""
import sys
import threading
import time

import pytest

from worldcore.kernel import Kernel
from worldcore.kernel.execution import ExecutionRequest, KernelExecutionGateway
from worldcore.kernel.supervisor import ExecutionAlreadyInProgress, ExecutionSupervisor
from worldcore.plugins.sandbox import PluginProcessSupervisor, SandboxExecutionCancelled


def _request(tmp_path):
    (tmp_path / "main.py").write_text("# launcher-owned entrypoint\n")
    return ExecutionRequest(
        tenant_id="tenant.example",
        module_id="plugin.sample",
        plugin_id="sample.plugin",
        version="1.0.0",
        permission="plugin.execute",
        package_root=str(tmp_path),
        entrypoint="main.py",
        payload={"value": 7},
        cpu_units=1,
        memory_mb=16,
    )


def _kernel(tmp_path):
    kernel = Kernel(tmp_path / "kernel.sqlite3")
    kernel.register_module("plugin.sample", "1.0.0")
    kernel.enable_module("plugin.sample")
    kernel.grant_tenant_capability("tenant.example", "plugin.sample", "plugin.execute")
    kernel.resources.set_module_limits("plugin.sample", cpu_units=10, memory_mb=128)
    return kernel


def _supervisor(kernel):
    launcher = [
        sys.executable, "-c",
        "import json,sys; req=json.load(sys.stdin); "
        "print(json.dumps({'tenant':req['payload']['tenant_id']}))",
    ]
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor(launcher))
    return ExecutionSupervisor(kernel, gateway)


def test_supervisor_persists_success_and_is_idempotent(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    request = _request(tmp_path)
    first = supervisor.run("exec-001", request)
    second = supervisor.run("exec-001", request)
    assert first["status"] == "succeeded"
    assert second == first
    assert first["result"]["output"] == {"tenant": "tenant.example"}


def test_supervisor_rejects_execution_id_reuse_with_different_request(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    supervisor.run("exec-002", _request(tmp_path))
    changed = _request(tmp_path)
    changed.payload["value"] = 99
    with pytest.raises(ValueError, match="different request content"):
        supervisor.run("exec-002", changed)


def test_supervisor_records_failure(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel, PluginProcessSupervisor([sys.executable, "-c", "raise SystemExit(4)"])
    )
    supervisor = ExecutionSupervisor(kernel, gateway)
    with pytest.raises(Exception):
        supervisor.run("exec-003", _request(tmp_path))
    assert supervisor.get("exec-003")["status"] == "failed"


def test_recovery_marks_inflight_as_interrupted_without_replay(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-004", "tenant.example", "plugin.sample", "a" * 64, "2026-01-01T00:00:00+00:00"
    )
    kernel.store.transition_execution(
        "exec-004", "queued", "running", "2026-01-01T00:00:01+00:00"
    )
    launcher = [sys.executable, "-c", "print('{}')"]
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor(launcher))
    recovered = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-01-02T00:00:00+00:00",
    )
    assert recovered.recovered_on_startup == 1
    assert recovered.get("exec-004")["status"] == "interrupted"
    assert kernel.store.audit_integrity()["ok"] is True


def test_store_rejects_terminal_state_transition(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-terminal", "tenant.example", "plugin.sample", "b" * 64,
        "2026-01-01T00:00:00+00:00",
    )
    kernel.store.transition_execution(
        "exec-terminal", "queued", "running", "2026-01-01T00:00:01+00:00"
    )
    kernel.store.transition_execution(
        "exec-terminal", "running", "succeeded", "2026-01-01T00:00:02+00:00",
        result={"ok": True},
    )
    with pytest.raises(ValueError, match="invalid execution state transition"):
        kernel.store.transition_execution(
            "exec-terminal", "succeeded", "running", "2026-01-01T00:00:03+00:00"
        )

 

def test_supervisor_does_not_recover_shared_store_unless_explicit(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-live", "tenant.example", "plugin.sample", "c" * 64,
        "2026-01-01T00:00:00+00:00",
    )
    kernel.store.transition_execution(
        "exec-live", "queued", "running", "2026-01-01T00:00:01+00:00"
    )
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    observer = ExecutionSupervisor(kernel, gateway)
    assert observer.recovered_on_startup == 0
    assert observer.get("exec-live")["status"] == "running"
    with pytest.raises(ValueError, match="recovery_before is required"):
        ExecutionSupervisor(kernel, gateway, recover_on_startup=True)
    recovery = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-01-02T00:00:00+00:00",
    )
    assert recovery.recovered_on_startup == 1
    assert recovery.get("exec-live")["status"] == "interrupted"


def test_store_get_execution_returns_one_record(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-single", "tenant.example", "plugin.sample", "d" * 64,
        "2026-01-01T00:00:00+00:00",
    )
    record = kernel.store.get_execution("exec-single")
    assert record is not None
    assert record["execution_id"] == "exec-single"
    assert kernel.store.get_execution("missing") is None


def test_started_audit_failure_rolls_back_execution_claim(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    original_append = kernel.store._append_event_transaction

    def fail_started_event(connection, event_id, event_name, payload, occurred_at, actor_id="system"):
        if event_name == "kernel.execution.started":
            raise RuntimeError("audit storage unavailable")
        return original_append(connection, event_id, event_name, payload, occurred_at, actor_id)

    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_started_event)
    supervisor = _supervisor(kernel)
    with pytest.raises(RuntimeError, match="audit storage unavailable"):
        supervisor.run("exec-audit-failure", _request(tmp_path))
    record = supervisor.get("exec-audit-failure")
    assert record["status"] == "queued"
    assert record["owner_token"] is None
    assert not any(item["event_id"] == "execution:exec-audit-failure:started"
                   for item in kernel.list_audit())


def test_success_audit_failure_keeps_execution_recoverable_not_failed(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    original_append = kernel.store._append_event_transaction

    def fail_success_audit(connection, event_id, event_name, payload, occurred_at, actor_id="system"):
        if event_name == "kernel.execution.succeeded":
            raise OSError("success audit unavailable")
        return original_append(connection, event_id, event_name, payload, occurred_at, actor_id)

    monkeypatch.setattr(kernel.store, "_append_event_transaction", fail_success_audit)
    with pytest.raises(OSError, match="success audit unavailable"):
        supervisor.run("exec-success-atomic", _request(tmp_path))
    record = supervisor.get("exec-success-atomic")
    assert record["status"] == "running"
    assert record["owner_token"] is not None
    assert not any(item["event_id"] == "execution:exec-success-atomic:failed"
                   for item in kernel.list_audit())


def test_supervisor_cancellation_persists_cancelled_and_releases_resources(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout_seconds=4,
        ),
    )
    supervisor = ExecutionSupervisor(kernel, gateway)
    errors = []

    def run():
        try:
            supervisor.run("exec-cancelled", _request(tmp_path))
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    deadline = time.monotonic() + 2
    cancelled = False
    while time.monotonic() < deadline and worker.is_alive():
        cancelled = supervisor.cancel("exec-cancelled")
        if cancelled:
            break
        time.sleep(0.01)
    worker.join(timeout=2)
    assert cancelled is True
    assert not worker.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionCancelled)
    assert supervisor.get("exec-cancelled")["status"] == "cancelled"
    assert kernel.resources.usage("plugin.sample").cpu_units == 0
    assert kernel.resources.usage("plugin.sample").memory_mb == 0


def test_recovery_preserves_recently_updated_running_execution(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-recent", "tenant.example", "plugin.sample", "e" * 64,
        "2026-12-18T14:00:00+00:00",
    )
    kernel.store.transition_execution(
        "exec-recent", "queued", "running", "2026-12-18T14:05:00+00:00"
    )
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    recovery = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-12-18T14:04:00+00:00",
    )
    assert recovery.recovered_on_startup == 0
    assert recovery.get("exec-recent")["status"] == "running"


def test_recovery_requires_explicit_stale_cutoff(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    with pytest.raises(ValueError, match="recovery_before is required"):
        ExecutionSupervisor(kernel, gateway, recover_on_startup=True)


@pytest.mark.parametrize("bad_timestamp", [
    "", "not-a-date", "2026-12-18T10:00:00", "2026-12-18T10:00:00Zjunk",
])
def test_execution_writes_reject_invalid_or_naive_timestamps(tmp_path, bad_timestamp):
    kernel = _kernel(tmp_path)
    with pytest.raises(ValueError):
        kernel.store.create_execution(
            "exec-bad-created-at", "tenant.example", "plugin.sample", "a" * 64,
            bad_timestamp,
        )
    kernel.store.create_execution(
        "exec-valid-time", "tenant.example", "plugin.sample", "b" * 64,
        "2026-12-18T10:00:00Z",
    )
    with pytest.raises(ValueError):
        kernel.store.transition_execution(
            "exec-valid-time", "queued", "running", bad_timestamp,
        )
    assert kernel.store.get_execution("exec-valid-time")["status"] == "queued"


def test_execution_lease_has_single_atomic_owner(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-lease", "tenant.example", "plugin.sample", "a" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "exec-lease", "worker-a", "2026-12-18T10:00:01Z",
        "2026-12-18T10:05:01Z",
    )
    assert not kernel.store.claim_execution(
        "exec-lease", "worker-b", "2026-12-18T10:00:02Z",
        "2026-12-18T10:05:02Z",
    )
    assert not kernel.store.heartbeat_execution(
        "exec-lease", "worker-b", "2026-12-18T10:00:03Z",
        "2026-12-18T10:05:03Z",
    )
    assert kernel.store.heartbeat_execution(
        "exec-lease", "worker-a", "2026-12-18T10:01:00Z",
        "2026-12-18T10:06:00Z",
    )
    assert not kernel.store.heartbeat_execution(
        "exec-lease", "worker-a", "2026-12-18T10:00:30Z",
        "2026-12-18T10:07:00Z",
    )


def test_execution_lease_rejects_expiry_before_heartbeat(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-lease-invalid", "tenant.example", "plugin.sample", "b" * 64,
        "2026-12-18T10:00:00Z",
    )
    with pytest.raises(ValueError, match="later than heartbeat_at"):
        kernel.store.claim_execution(
            "exec-lease-invalid", "worker-a", "2026-12-18T10:00:02Z",
            "2026-12-18T10:00:01Z",
        )
    assert kernel.store.get_execution("exec-lease-invalid")["status"] == "queued"


def test_recovery_compares_timezone_offsets_as_instants(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-offset-stale", "tenant.example", "plugin.sample", "f" * 64,
        "2026-12-18T10:00:00+02:00",
    )
    kernel.store.transition_execution(
        "exec-offset-stale", "queued", "running", "2026-12-18T10:00:00+02:00"
    )
    kernel.store.create_execution(
        "exec-offset-fresh", "tenant.example", "plugin.sample", "1" * 64,
        "2026-12-18T10:00:00-02:00",
    )
    kernel.store.transition_execution(
        "exec-offset-fresh", "queued", "running", "2026-12-18T10:00:00-02:00"
    )
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    recovery = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-12-18T09:00:00+00:00",
    )
    assert recovery.recovered_on_startup == 1
    assert recovery.get("exec-offset-stale")["status"] == "interrupted"
    assert recovery.get("exec-offset-fresh")["status"] == "running"


def test_owned_transition_requires_matching_unexpired_lease(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-owned-transition", "tenant.example", "plugin.sample", "9" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "exec-owned-transition", "worker-a", "2026-12-18T10:00:01Z",
        "2026-12-18T10:05:01Z",
    )
    assert not kernel.store.transition_execution_owned(
        "exec-owned-transition", "worker-b", "running", "succeeded",
        "2026-12-18T10:00:02Z", result={"ok": True},
    )
    assert not kernel.store.transition_execution_owned(
        "exec-owned-transition", "worker-a", "running", "succeeded",
        "2026-12-18T10:06:00Z", result={"ok": True},
    )
    assert kernel.store.get_execution("exec-owned-transition")["status"] == "running"
    assert kernel.store.transition_execution_owned(
        "exec-owned-transition", "worker-a", "running", "succeeded",
        "2026-12-18T10:01:00Z", result={"ok": True},
    )
    record = kernel.store.get_execution("exec-owned-transition")
    assert record["status"] == "succeeded"
    assert record["owner_token"] is None
    assert record["lease_expires_at"] is None


def test_owned_transition_rejects_missing_owner_and_invalid_terminal_data(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-owned-invalid", "tenant.example", "plugin.sample", "8" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "exec-owned-invalid", "worker-a", "2026-12-18T10:00:01Z",
        "2026-12-18T10:05:01Z",
    )
    with pytest.raises(ValueError, match="owner_token"):
        kernel.store.transition_execution_owned(
            "exec-owned-invalid", " ", "running", "failed",
            "2026-12-18T10:01:00Z", error_code="RuntimeError",
        )
    with pytest.raises(ValueError, match="error_code"):
        kernel.store.transition_execution_owned(
            "exec-owned-invalid", "worker-a", "running", "failed",
            "2026-12-18T10:01:00Z",
        )
    assert kernel.store.get_execution("exec-owned-invalid")["status"] == "running"


def test_supervisor_claims_and_releases_durable_lease(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    record = supervisor.run("exec-managed-lease", _request(tmp_path))
    assert record["status"] == "succeeded"
    assert record["owner_token"] is None
    assert record["lease_expires_at"] is None
    assert record["heartbeat_at"] is not None


def test_supervisor_renews_lease_during_long_execution(tmp_path):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(
        kernel,
        PluginProcessSupervisor([
            sys.executable, "-c",
            "import json,sys,time; json.load(sys.stdin); time.sleep(0.35); print('{}')",
        ]),
    )
    supervisor = ExecutionSupervisor(
        kernel, gateway, lease_seconds=0.2, heartbeat_interval_seconds=0.04,
    )
    record = supervisor.run("exec-heartbeat-renewal", _request(tmp_path))
    assert record["status"] == "succeeded"
    assert record["heartbeat_at"] is not None


@pytest.mark.parametrize("lease,interval", [(0, 1), (1, 0), (1, 1), (float("inf"), 0.1)])
def test_supervisor_rejects_invalid_lease_timing(tmp_path, lease, interval):
    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    with pytest.raises(ValueError):
        ExecutionSupervisor(
            kernel, gateway, lease_seconds=lease,
            heartbeat_interval_seconds=interval,
        )


def test_expired_lease_recovery_fences_previous_worker(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-expired-fence", "tenant.example", "plugin.sample", "2" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "exec-expired-fence", "old-worker", "2026-12-18T10:00:01Z",
        "2026-12-18T10:01:00Z",
    )
    recovered = kernel.store.recover_interrupted_executions(
        "2026-12-18T10:02:00Z", older_than="2026-12-18T10:00:00Z",
    )
    assert recovered == 1
    record = kernel.store.get_execution("exec-expired-fence")
    assert record["status"] == "interrupted"
    assert record["owner_token"] is None
    assert record["lease_expires_at"] is None
    assert not kernel.store.heartbeat_execution(
        "exec-expired-fence", "old-worker", "2026-12-18T10:02:01Z",
        "2026-12-18T10:03:00Z",
    )
    assert not kernel.store.transition_execution_owned(
        "exec-expired-fence", "old-worker", "running", "succeeded",
        "2026-12-18T10:02:02Z", result={"late": True},
    )
    assert kernel.store.get_execution("exec-expired-fence")["status"] == "interrupted"


def test_recovery_preserves_unexpired_lease_even_if_created_before_cutoff(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "exec-live-lease", "tenant.example", "plugin.sample", "3" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "exec-live-lease", "live-worker", "2026-12-18T10:00:01Z",
        "2026-12-18T10:10:00Z",
    )
    recovered = kernel.store.recover_interrupted_executions(
        "2026-12-18T10:05:00Z", older_than="2026-12-18T10:01:00Z",
    )
    assert recovered == 0
    record = kernel.store.get_execution("exec-live-lease")
    assert record["status"] == "running"
    assert record["owner_token"] == "live-worker"
    assert record["lease_expires_at"] == "2026-12-18T10:10:00Z"


def test_recovery_preview_is_read_only_and_explains_reason(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "preview-expired", "tenant.example", "plugin.sample", "4" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "preview-expired", "worker-a", "2026-12-18T10:00:01Z",
        "2026-12-18T10:01:00Z",
    )
    kernel.store.create_execution(
        "preview-legacy", "tenant.example", "plugin.sample", "5" * 64,
        "2026-12-18T09:00:00Z",
    )
    assert kernel.store.transition_execution(
        "preview-legacy", "queued", "running", "2026-12-18T09:00:01Z",
    )
    candidates = kernel.store.list_recoverable_executions(
        "2026-12-18T10:02:00Z", older_than="2026-12-18T09:30:00Z",
    )
    by_id = {item["execution_id"]: item for item in candidates}
    assert by_id["preview-expired"]["recovery_reason"] == "expired_lease"
    assert by_id["preview-legacy"]["recovery_reason"] == "legacy_stale_timestamp"
    assert kernel.store.get_execution("preview-expired")["status"] == "running"
    assert kernel.store.get_execution("preview-expired")["owner_token"] == "worker-a"
    assert kernel.store.get_execution("preview-legacy")["status"] == "running"


def test_recovery_preview_excludes_unexpired_and_terminal_executions(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "preview-live", "tenant.example", "plugin.sample", "6" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.claim_execution(
        "preview-live", "worker-live", "2026-12-18T10:00:01Z",
        "2026-12-18T10:10:00Z",
    )
    kernel.store.create_execution(
        "preview-done", "tenant.example", "plugin.sample", "7" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.transition_execution(
        "preview-done", "queued", "interrupted", "2026-12-18T10:00:01Z",
        error_code="previous_failure",
    )
    candidates = kernel.store.list_recoverable_executions(
        "2026-12-18T10:05:00Z", older_than="2026-12-18T09:00:00Z",
    )
    assert candidates == []


def test_explicit_retry_creates_one_same_request_child(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "retry-parent", "tenant.example", "plugin.sample", "a" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.transition_execution(
        "retry-parent", "queued", "interrupted", "2026-12-18T10:01:00Z",
        error_code="process_restart",
    )
    assert kernel.store.create_retry_execution(
        "retry-parent", "retry-child", "2026-12-18T10:02:00Z",
    )
    child = kernel.store.get_execution("retry-child")
    assert child["status"] == "queued"
    assert child["tenant_id"] == "tenant.example"
    assert child["module_id"] == "plugin.sample"
    assert child["request_hash"] == "a" * 64
    assert not kernel.store.create_retry_execution(
        "retry-parent", "retry-child", "2026-12-18T10:03:00Z",
    )
    with pytest.raises(ValueError, match="already has an explicit retry"):
        kernel.store.create_retry_execution(
            "retry-parent", "retry-child-2", "2026-12-18T10:04:00Z",
        )


@pytest.mark.parametrize("parent_status", ["queued", "running", "succeeded", "cancelled"])
def test_explicit_retry_rejects_non_retryable_parent(tmp_path, parent_status):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "retry-not-eligible", "tenant.example", "plugin.sample", "b" * 64,
        "2026-12-18T10:00:00Z",
    )
    if parent_status == "running":
        assert kernel.store.transition_execution(
            "retry-not-eligible", "queued", "running", "2026-12-18T10:00:01Z",
        )
    elif parent_status == "succeeded":
        assert kernel.store.transition_execution(
            "retry-not-eligible", "queued", "running", "2026-12-18T10:00:01Z",
        ) is True
        assert kernel.store.transition_execution(
            "retry-not-eligible", "running", "succeeded", "2026-12-18T10:00:02Z",
            result={"ok": True},
        )
    elif parent_status == "cancelled":
        assert kernel.store.transition_execution(
            "retry-not-eligible", "queued", "running", "2026-12-18T10:00:01Z",
        )
        assert kernel.store.transition_execution(
            "retry-not-eligible", "running", "cancelled", "2026-12-18T10:00:02Z",
            error_code="operator_cancelled",
        )
    with pytest.raises(ValueError, match="only failed or interrupted"):
        kernel.store.create_retry_execution(
            "retry-not-eligible", "retry-forbidden", "2026-12-18T10:00:02Z",
        )


def test_explicit_retry_rejects_unknown_parent_and_id_collision(tmp_path):
    kernel = _kernel(tmp_path)
    with pytest.raises(ValueError, match="does not exist"):
        kernel.store.create_retry_execution(
            "missing-parent", "retry-orphan", "2026-12-18T10:00:00Z",
        )
    kernel.store.create_execution(
        "retry-collision", "tenant.other", "plugin.other", "c" * 64,
        "2026-12-18T10:00:00Z",
    )
    kernel.store.create_execution(
        "retry-parent-collision", "tenant.example", "plugin.sample", "d" * 64,
        "2026-12-18T10:00:00Z",
    )
    assert kernel.store.transition_execution(
        "retry-parent-collision", "queued", "interrupted", "2026-12-18T10:00:01Z",
        error_code="process_restart",
    )
    with pytest.raises(ValueError, match="different request content"):
        kernel.store.create_retry_execution(
            "retry-parent-collision", "retry-collision", "2026-12-18T10:00:02Z",
        )


def test_execution_dependencies_gate_readiness_until_prerequisites_succeed(tmp_path):
    kernel = _kernel(tmp_path)
    for execution_id, stamp in [
        ("dep-a", "2026-12-18T10:00:00Z"),
        ("dep-b", "2026-12-18T10:01:00Z"),
        ("dep-c", "2026-12-18T10:02:00Z"),
    ]:
        kernel.store.create_execution(
            execution_id, "tenant.example", "plugin.sample", "e" * 64, stamp,
        )
    assert kernel.store.add_execution_dependency(
        "dep-c", "dep-a", "2026-12-18T10:03:00Z",
    )
    assert kernel.store.add_execution_dependency(
        "dep-c", "dep-b", "2026-12-18T10:03:01Z",
    )
    assert not kernel.store.add_execution_dependency(
        "dep-c", "dep-a", "2026-12-18T10:03:02Z",
    )
    assert [row["execution_id"] for row in kernel.store.list_ready_executions()] == [
        "dep-a", "dep-b",
    ]
    assert kernel.store.transition_execution(
        "dep-a", "queued", "running", "2026-12-18T10:04:00Z",
    )
    assert "dep-c" not in [
        row["execution_id"] for row in kernel.store.list_ready_executions()
    ]
    assert kernel.store.transition_execution(
        "dep-a", "running", "succeeded", "2026-12-18T10:05:02Z",
        result={"ok": True},
    )
    assert "dep-c" not in [
        row["execution_id"] for row in kernel.store.list_ready_executions()
    ]
    assert kernel.store.transition_execution(
        "dep-b", "queued", "running", "2026-12-18T10:06:00Z",
    )
    assert kernel.store.transition_execution(
        "dep-b", "running", "succeeded", "2026-12-18T10:06:01Z",
        result={"ok": True},
    )
    assert [row["execution_id"] for row in kernel.store.list_ready_executions()] == ["dep-c"]


def test_execution_dependencies_reject_cycles_cross_tenant_and_late_changes(tmp_path):
    kernel = _kernel(tmp_path)
    for execution_id, tenant in [
        ("graph-a", "tenant.example"),
        ("graph-b", "tenant.example"),
        ("graph-c", "tenant.example"),
        ("graph-other", "tenant.other"),
    ]:
        kernel.store.create_execution(
            execution_id, tenant, "plugin.sample", "f" * 64,
            "2026-12-18T10:00:00Z",
        )
    assert kernel.store.add_execution_dependency(
        "graph-b", "graph-a", "2026-12-18T10:01:00Z",
    )
    assert kernel.store.add_execution_dependency(
        "graph-c", "graph-b", "2026-12-18T10:02:00Z",
    )
    with pytest.raises(ValueError, match="cycle"):
        kernel.store.add_execution_dependency(
            "graph-a", "graph-c", "2026-12-18T10:03:00Z",
        )
    with pytest.raises(ValueError, match="tenant boundaries"):
        kernel.store.add_execution_dependency(
            "graph-a", "graph-other", "2026-12-18T10:03:00Z",
        )
    assert kernel.store.transition_execution(
        "graph-a", "queued", "running", "2026-12-18T10:04:00Z",
    )
    with pytest.raises(ValueError, match="only be changed while execution is queued"):
        kernel.store.add_execution_dependency(
            "graph-a", "graph-b", "2026-12-18T10:05:00Z",
        )


def test_execution_dependency_rejects_missing_and_self_reference(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "graph-self", "tenant.example", "plugin.sample", "1" * 64,
        "2026-12-18T10:00:00Z",
    )
    with pytest.raises(ValueError, match="itself"):
        kernel.store.add_execution_dependency(
            "graph-self", "graph-self", "2026-12-18T10:01:00Z",
        )
    with pytest.raises(ValueError, match="both executions must exist"):
        kernel.store.add_execution_dependency(
            "graph-self", "missing", "2026-12-18T10:01:00Z",
        )


def test_execution_priority_orders_ready_work_and_is_queued_only(tmp_path):
    kernel = _kernel(tmp_path)
    for execution_id, stamp in [
        ("priority-low", "2026-12-18T10:00:00Z"),
        ("priority-normal", "2026-12-18T10:01:00Z"),
        ("priority-high", "2026-12-18T10:02:00Z"),
    ]:
        kernel.store.create_execution(
            execution_id, "tenant.example", "plugin.sample", "a" * 64, stamp,
        )
    assert kernel.store.set_execution_priority("priority-low", -10)
    assert kernel.store.set_execution_priority("priority-high", 50)
    assert not kernel.store.set_execution_priority("priority-high", 50)
    ready = kernel.store.list_ready_executions()
    assert [row["execution_id"] for row in ready] == [
        "priority-high", "priority-normal", "priority-low",
    ]
    assert [row["priority"] for row in ready] == [50, 0, -10]
    assert kernel.store.transition_execution(
        "priority-high", "queued", "running", "2026-12-18T10:03:00Z",
    )
    with pytest.raises(ValueError, match="only be changed while execution is queued"):
        kernel.store.set_execution_priority("priority-high", 75)


@pytest.mark.parametrize("priority", [True, 1.5, "5", -101, 101])
def test_execution_priority_rejects_invalid_values(tmp_path, priority):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "priority-invalid", "tenant.example", "plugin.sample", "b" * 64,
        "2026-12-18T10:00:00Z",
    )
    with pytest.raises(ValueError, match="priority"):
        kernel.store.set_execution_priority("priority-invalid", priority)


def test_execution_priority_aging_prevents_indefinite_starvation(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "aging-old-low", "tenant.example", "plugin.sample", "c" * 64,
        "2026-12-18T10:00:00Z",
    )
    kernel.store.create_execution(
        "aging-new-high", "tenant.example", "plugin.sample", "d" * 64,
        "2026-12-18T10:20:00Z",
    )
    assert kernel.store.set_execution_priority("aging-old-low", -10)
    assert kernel.store.set_execution_priority("aging-new-high", 100)
    ready = kernel.store.list_ready_executions(
        as_of="2026-12-18T19:10:00Z", aging_interval_seconds=300,
    )
    assert ready[0]["execution_id"] == "aging-old-low"
    assert ready[0]["priority"] == -10
    assert ready[0]["effective_priority"] == 100
    assert ready[1]["effective_priority"] == 100


def test_execution_priority_aging_validates_clock_and_interval(tmp_path):
    kernel = _kernel(tmp_path)
    with pytest.raises(ValueError, match="aging_interval_seconds"):
        kernel.store.list_ready_executions(aging_interval_seconds=True)
    with pytest.raises(ValueError, match="as_of"):
        kernel.store.list_ready_executions(as_of="2026-12-18T10:00:00")


def test_capability_revocation_cancels_active_execution(tmp_path):
    kernel = _kernel(tmp_path)

    class RevocationAwareGateway:
        def __init__(self):
            self.started = threading.Event()
            self.cancelled = threading.Event()

        def execute(self, request, *, execution_id=None):
            self.started.set()
            if not self.cancelled.wait(timeout=3):
                raise TimeoutError("revocation did not stop execution")
            raise SandboxExecutionCancelled("capability revoked")

        def cancel(self, execution_id):
            self.cancelled.set()
            return True

    gateway = RevocationAwareGateway()
    supervisor = ExecutionSupervisor(kernel, gateway)
    errors = []

    def run():
        try:
            supervisor.run("exec-revoked", _request(tmp_path))
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert gateway.started.wait(timeout=2)

    assert kernel.revoke_tenant_capability("tenant.example", "plugin.sample", "plugin.execute") is True
    worker.join(timeout=2)

    assert not worker.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionCancelled)
    assert supervisor.get("exec-revoked")["status"] == "cancelled"
    assert kernel.resources.usage("plugin.sample").cpu_units == 0
    assert kernel.resources.usage("plugin.sample").memory_mb == 0

    supervisor.close()


def test_capability_revocation_during_claim_is_latched_before_sandbox_start(
    tmp_path, monkeypatch
):
    kernel = _kernel(tmp_path)
    process_supervisor = PluginProcessSupervisor([
        sys.executable, "-c", "raise SystemExit('must not launch')"
    ])
    gateway = KernelExecutionGateway(kernel, process_supervisor)
    supervisor = ExecutionSupervisor(kernel, gateway)
    original_claim = kernel.store.claim_execution

    def revoke_immediately_after_claim(*args, **kwargs):
        claimed = original_claim(*args, **kwargs)
        kernel.revoke_capability("plugin.sample", "plugin.execute")
        return claimed

    monkeypatch.setattr(kernel.store, "claim_execution", revoke_immediately_after_claim)
    with pytest.raises(PermissionError):
        supervisor.run("revoke-during-claim", _request(tmp_path))
    assert supervisor.get("revoke-during-claim")["status"] == "failed"
    assert "revoke-during-claim" not in process_supervisor._starting_ids
    assert "revoke-during-claim" not in process_supervisor._cancelled_ids


def test_prepare_persists_queued_execution_before_worker_dispatch(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    request = _request(tmp_path)
    prepared = supervisor.prepare("prepared-execution", request)
    assert prepared["status"] == "queued"
    assert supervisor.get("prepared-execution")["status"] == "queued"
    completed = supervisor.run("prepared-execution", request)
    assert completed["status"] == "succeeded"


def test_cancel_queued_execution_is_durable(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    prepared = supervisor.prepare("queued-cancel", _request(tmp_path))
    assert prepared["status"] == "queued"
    assert supervisor.cancel_queued("queued-cancel") is True
    assert supervisor.get("queued-cancel")["status"] == "cancelled"



def test_tenant_capability_revocation_cancels_only_matching_tenant(tmp_path):
    kernel = _kernel(tmp_path)

    class TenantAwareGateway:
        def __init__(self):
            self.started = {"tenant.example": threading.Event(), "tenant.other": threading.Event()}
            self.cancelled = []
            self.release = threading.Event()

        def execute(self, request, *, execution_id=None):
            self.started[request.tenant_id].set()
            if not self.release.wait(timeout=3):
                raise TimeoutError("test execution was not released")
            if request.tenant_id == "tenant.example":
                raise SandboxExecutionCancelled("tenant grant revoked")
            from types import SimpleNamespace
            return SimpleNamespace(
                plugin_id=request.plugin_id, return_code=0, output={"tenant": request.tenant_id}
            )

        def cancel(self, execution_id):
            self.cancelled.append(execution_id)
            return True

    kernel.grant_tenant_capability("tenant.other", "plugin.sample", "plugin.execute")
    gateway = TenantAwareGateway()
    supervisor = ExecutionSupervisor(kernel, gateway)
    from dataclasses import replace
    request_a = _request(tmp_path)
    request_b = replace(_request(tmp_path), tenant_id="tenant.other")
    errors = []

    def run(execution_id, request):
        try:
            supervisor.run(execution_id, request)
        except Exception as exc:
            errors.append(exc)

    first = threading.Thread(target=run, args=("tenant-a-exec", request_a))
    second = threading.Thread(target=run, args=("tenant-b-exec", request_b))
    first.start()
    second.start()
    assert gateway.started["tenant.example"].wait(timeout=2)
    assert gateway.started["tenant.other"].wait(timeout=2)

    assert kernel.revoke_tenant_capability(
        "tenant.example", "plugin.sample", "plugin.execute"
    )
    assert gateway.cancelled == ["tenant-a-exec"]
    gateway.release.set()
    first.join(timeout=2)
    second.join(timeout=2)
    assert not first.is_alive()
    assert not second.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SandboxExecutionCancelled)
    assert supervisor.get("tenant-b-exec")["status"] == "succeeded"
    supervisor.close()



def test_terminal_execution_state_and_audit_event_are_atomic(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    original = kernel.store._append_event_transaction

    def fail_terminal_audit(connection, event_id, event_name, payload, occurred_at, actor_id="system"):
        if event_name in {"kernel.execution.succeeded", "kernel.execution.failed"}:
            raise OSError("audit database unavailable")
        return original(connection, event_id, event_name, payload, occurred_at, actor_id)

    monkeypatch.setattr(
        kernel.store, "_append_event_transaction", fail_terminal_audit
    )
    with pytest.raises(OSError, match="audit database unavailable"):
        supervisor.run("atomic-terminal", _request(tmp_path))
    record = supervisor.get("atomic-terminal")
    assert record["status"] == "running"
    assert record["owner_token"] is not None
    assert not any(
        item["event_id"] == "execution:atomic-terminal:succeeded"
        for item in kernel.list_audit()
    )
    assert not any(
        item["event_id"] == "execution:atomic-terminal:failed"
        for item in kernel.list_audit()
    )

    monkeypatch.setattr(kernel.store, "_append_event_transaction", original)
    assert kernel.store.recover_interrupted_executions(
        "2099-01-01T00:00:00Z", older_than="2098-12-31T23:59:00Z"
    ) == 1
    assert supervisor.get("atomic-terminal")["status"] == "interrupted"


def test_cancel_rejects_execution_not_owned_by_supervisor(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    assert supervisor.cancel("never-submitted") is False
    assert supervisor.cancel("") is False
    assert supervisor.gateway.supervisor._cancelled_ids == set()


def test_supervisor_can_cancel_prepared_execution_before_worker_claim(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    request = _request(tmp_path)
    supervisor.prepare("cancel-before-claim", request)

    assert supervisor.cancel("cancel-before-claim") is True
    assert supervisor.get("cancel-before-claim")["status"] == "cancelled"
    assert kernel.store.audit_integrity()["ok"] is True
    assert supervisor.run("cancel-before-claim", request)["status"] == "cancelled"


def test_execution_metrics_are_aggregate_and_tenant_safe(tmp_path):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    supervisor.prepare("metrics-queued", _request(tmp_path))
    metrics = supervisor.metrics()

    assert metrics["execution_counts"]["queued"] == 1
    assert metrics["execution_counts"]["running"] == 0
    assert metrics["active_workers"] == 0
    assert "tenant.example" not in repr(metrics)
    assert metrics["lease_renewal_failures"] == 0


def test_cancel_during_supervisor_startup_is_latched_before_record_creation(tmp_path, monkeypatch):
    kernel = _kernel(tmp_path)
    supervisor = _supervisor(kernel)
    request = _request(tmp_path)
    entered_create = threading.Event()
    release_create = threading.Event()
    original_create = kernel.store.create_execution
    result = []
    errors = []

    def delayed_create(*args, **kwargs):
        entered_create.set()
        assert release_create.wait(timeout=2)
        return original_create(*args, **kwargs)

    monkeypatch.setattr(kernel.store, "create_execution", delayed_create)

    def run():
        try:
            result.append(supervisor.run("cancel-during-startup", request))
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run)
    worker.start()
    assert entered_create.wait(timeout=2)
    assert supervisor.cancel("cancel-during-startup") is True
    release_create.set()
    worker.join(timeout=3)

    assert not worker.is_alive()
    assert errors == []
    assert result[0]["status"] == "cancelled"
    assert kernel.store.audit_integrity()["ok"] is True


def test_interrupted_execution_is_never_replayed_automatically(tmp_path):
    kernel = _kernel(tmp_path)
    kernel.store.create_execution(
        "interrupted-no-replay", "tenant.example", "plugin.sample", "f" * 64,
        "2026-01-01T00:00:00Z",
    )
    kernel.store.transition_execution(
        "interrupted-no-replay", "queued", "running", "2026-01-01T00:00:01Z",
    )

    class CountingGateway:
        def __init__(self):
            self.calls = 0
        def execute(self, request, *, execution_id=None):
            self.calls += 1
            raise AssertionError("interrupted execution must not be replayed")
        def cancel(self, execution_id):
            return False
        def clear_cancelled(self, execution_id):
            return None

    gateway = CountingGateway()
    supervisor = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-01-02T00:00:00Z",
    )
    record = supervisor.run("interrupted-no-replay", _request(tmp_path))

    assert record["status"] == "interrupted"
    assert gateway.calls == 0


def test_supervisor_startup_recovery_runs_inside_exclusive_store_lock(tmp_path, monkeypatch):
    from contextlib import contextmanager

    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    original_lock = kernel.store.exclusive_recovery_lock
    original_recover = kernel.store.recover_interrupted_executions
    state = {"locked": False}

    @contextmanager
    def tracked_lock():
        with original_lock():
            state["locked"] = True
            try:
                yield
            finally:
                state["locked"] = False

    def checked_recovery(*args, **kwargs):
        assert state["locked"] is True
        return original_recover(*args, **kwargs)

    monkeypatch.setattr(kernel.store, "exclusive_recovery_lock", tracked_lock)
    monkeypatch.setattr(kernel.store, "recover_interrupted_executions", checked_recovery)

    supervisor = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-01-02T00:00:00Z",
    )

    assert supervisor.recovered_on_startup == 0
    assert state["locked"] is False
    supervisor.close()


def test_startup_recovery_cleans_only_durably_interrupted_cgroups(tmp_path):
    from worldcore.kernel.cgroup_v2 import CgroupV2Limits

    kernel = _kernel(tmp_path)
    execution_id = "crashed-cgroup-execution"
    kernel.store.create_execution(
        execution_id, "tenant.example", "plugin.sample", "a" * 64,
        "2026-01-01T00:00:00Z",
    )
    kernel.store.transition_execution(
        execution_id, "queued", "running", "2026-01-01T00:00:01Z",
    )

    class RecoveringCgroupManager:
        def __init__(self):
            self.recovered = []

        def create(self, execution_id, limits):
            raise AssertionError("startup recovery must not create cgroups")

        def terminate_and_remove(self, group):
            raise AssertionError("startup recovery must use execution identity")

        def recover_orphaned_execution(self, stale_id):
            assert kernel.store.get_execution(stale_id)["status"] == "interrupted"
            self.recovered.append(stale_id)
            return True

    cgroups = RecoveringCgroupManager()
    process_supervisor = PluginProcessSupervisor(
        ["trusted-launcher", "{cgroup_path}"],
        cgroup_manager=cgroups,
        cgroup_limits=CgroupV2Limits(),
    )
    gateway = KernelExecutionGateway(kernel, process_supervisor)
    recovered = ExecutionSupervisor(
        kernel, gateway, recover_on_startup=True,
        recovery_before="2026-01-02T00:00:00Z",
    )

    assert recovered.recovered_on_startup == 1
    assert cgroups.recovered == [execution_id]
    assert recovered.metrics()["orphan_process_recovery"] == {
        "cgroups_terminated_and_removed": 1,
        "cgroups_not_found": 0,
    }


def test_supervisor_recovery_lock_failure_prevents_event_subscriptions(tmp_path, monkeypatch):
    from contextlib import contextmanager

    kernel = _kernel(tmp_path)
    gateway = KernelExecutionGateway(kernel, PluginProcessSupervisor())
    before = kernel.events.subscriber_count()

    @contextmanager
    def unavailable_lock():
        raise RuntimeError("another process owns the recovery lock")
        yield

    monkeypatch.setattr(kernel.store, "exclusive_recovery_lock", unavailable_lock)

    with pytest.raises(RuntimeError, match="another process owns"):
        ExecutionSupervisor(
            kernel, gateway, recover_on_startup=True,
            recovery_before="2026-01-02T00:00:00Z",
        )

    assert kernel.events.subscriber_count() == before

