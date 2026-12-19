from __future__ import annotations

import sqlite3

import pytest

from worldcore.workflow_engine import WorkflowStore


def _definition(store: WorkflowStore, tenant: str = "tenant-a"):
    return store.create_definition(
        tenant_id=tenant, actor_id="admin-1", name="Supplier onboarding",
        description="Controlled supplier approval workflow",
        steps=[
            {"key": "verify", "title": "Verify supplier", "required_capability": "supplier.verify",
             "approval_required": True, "max_attempts": 2},
            {"key": "activate", "title": "Activate supplier", "required_capability": "supplier.activate",
             "approval_required": False, "max_attempts": 1},
        ],
    )


def _grant(store: WorkflowStore, principal: str, capability: str, tenant: str = "tenant-a"):
    return store.grant_capability(
        tenant_id=tenant, actor_id="admin-1", principal_ref=principal, capability=capability,
    )


def test_definitions_and_runs_are_tenant_scoped():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    assert store.list_definitions(tenant_id="tenant-b") == []
    assert store.get_definition(tenant_id="tenant-b", workflow_id=definition["workflow_id"]) is None
    with pytest.raises(sqlite3.IntegrityError):
        _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="run-001", input_data={"supplier_ref": "sup-1"},
    )
    assert store.get_run(tenant_id="tenant-b", run_id=run["run_id"]) is None
    assert store.list_runs(tenant_id="tenant-b") == []


def test_definition_rejects_duplicate_or_unsafe_step_keys_and_capabilities():
    store = WorkflowStore(":memory:")
    with pytest.raises(ValueError):
        store.create_definition(
            tenant_id="tenant-a", actor_id="admin", name="Bad duplicate",
            steps=[
                {"key": "same", "title": "One", "required_capability": "supplier.read"},
                {"key": "same", "title": "Two", "required_capability": "supplier.write"},
            ],
        )
    with pytest.raises(ValueError):
        store.create_definition(
            tenant_id="tenant-a", actor_id="admin", name="Bad capability",
            steps=[{"key": "step", "title": "Step", "required_capability": "../admin"}],
        )


def test_idempotency_replays_identical_run_and_rejects_changed_payload():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    first = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="same-key", input_data={"record": "A"},
    )
    replay = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="same-key", input_data={"record": "A"},
    )
    assert replay["run_id"] == first["run_id"]
    with pytest.raises(ValueError):
        store.start_run(
            tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
            idempotency_key="same-key", input_data={"record": "B"},
        )
    with pytest.raises(ValueError):
        store.start_run(
            tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
            idempotency_key="secret-key", input_data={"access_token": "do-not-store"},
        )


def test_approval_is_required_and_requester_cannot_approve_own_run():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="approval-run",
    )
    with pytest.raises(ValueError):
        store.approve_step(
            tenant_id="tenant-a", actor_id="requester", run_id=run["run_id"],
            step_key="verify", approval_reference="approval-1", expected_version=1,
        )
    _grant(store, "worker", "supplier.verify")
    with pytest.raises(ValueError):
        store.claim_step(
            tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        )
    approved = store.approve_step(
        tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
        step_key="verify", approval_reference="approval-record-1", expected_version=1,
    )
    assert approved["steps"][0]["status"] == "queued"
    assert approved["steps"][0]["approval_by"] == "approver"


def test_capability_gate_sequential_execution_and_terminal_success():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="sequential-run",
    )
    store.approve_step(
        tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
        step_key="verify", approval_reference="approval-2", expected_version=1,
    )
    _grant(store, "worker", "supplier.verify")
    _grant(store, "worker", "supplier.activate")
    first = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
    )
    version = first["steps"][0]["version"]
    with pytest.raises(ValueError):
        store.claim_step(
            tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="activate",
        )
    completed = store.complete_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        expected_version=version, success=True, result={"verified": True},
    )
    second = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="activate",
    )
    completed = store.complete_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="activate",
        expected_version=second["steps"][1]["version"], success=True,
        result={"supplier_status": "active"},
    )
    assert completed["status"] == "succeeded"


def test_retry_backoff_and_max_attempts_are_enforced():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="retry-run",
    )
    store.approve_step(
        tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
        step_key="verify", approval_reference="approval-3", expected_version=1,
    )
    _grant(store, "worker", "supplier.verify")
    claimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
    )
    action_key = claimed["steps"][0]["action_idempotency_key"]
    retried = store.complete_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        expected_version=claimed["steps"][0]["version"], success=False, error="temporary upstream failure",
        retry_delay_seconds=30,
    )
    assert retried["steps"][0]["status"] == "queued"
    with pytest.raises(ValueError):
        store.claim_step(
            tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        )
    with store._connect() as db:
        db.execute("UPDATE workflow_run_steps SET retry_after='2000-01-01T00:00:00Z' WHERE run_id=?",
                   (run["run_id"],))
    reclaimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
    )
    assert reclaimed["steps"][0]["action_idempotency_key"] == action_key
    failed = store.complete_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        expected_version=reclaimed["steps"][0]["version"], success=False, error="permanent failure",
    )
    assert failed["steps"][0]["status"] == "failed"
    assert failed["status"] == "failed"


def test_worker_lease_expires_and_another_capable_worker_can_reclaim():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="lease-run",
    )
    store.approve_step(
        tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
        step_key="verify", approval_reference="approval-4", expected_version=1,
    )
    _grant(store, "worker-a", "supplier.verify")
    _grant(store, "worker-b", "supplier.verify")
    claimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker-a", run_id=run["run_id"], step_key="verify",
    )
    with store._connect() as db:
        db.execute("UPDATE workflow_run_steps SET lease_until='2000-01-01T00:00:00Z' WHERE run_id=?",
                   (run["run_id"],))
    reclaimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker-b", run_id=run["run_id"], step_key="verify",
    )
    with pytest.raises(PermissionError):
        store.complete_step(
            tenant_id="tenant-a", actor_id="worker-a", run_id=run["run_id"], step_key="verify",
            expected_version=reclaimed["steps"][0]["version"], success=True,
        )
    assert reclaimed["steps"][0]["worker_ref"] == "worker-b"


def test_revoked_capability_blocks_claim_and_cancel_clears_running_leases():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="cancel-run",
    )
    store.approve_step(
        tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
        step_key="verify", approval_reference="approval-5", expected_version=1,
    )
    grant = _grant(store, "worker", "supplier.verify")
    store.revoke_capability(tenant_id="tenant-a", actor_id="admin-1", grant_id=grant["grant_id"])
    with pytest.raises(PermissionError):
        store.claim_step(
            tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
        )
    grant = _grant(store, "worker", "supplier.verify")
    claimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="verify",
    )
    with pytest.raises(PermissionError):
        store.cancel_run(
            tenant_id="tenant-a", actor_id="another-member", run_id=run["run_id"],
            expected_version=claimed["version"],
        )
    cancelled = store.cancel_run(
        tenant_id="tenant-a", actor_id="requester", run_id=run["run_id"],
        expected_version=claimed["version"],
    )
    assert cancelled["status"] == "cancelled"
    assert all(step["status"] == "skipped" for step in cancelled["steps"])


def test_workflow_audit_is_append_only():
    store = WorkflowStore(":memory:")
    definition = _definition(store)
    events = store.audit_history(
        tenant_id="tenant-a", entity_type="workflow", entity_id=definition["workflow_id"],
    )
    assert events
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE workflow_audit SET action='tampered' WHERE event_id=?",
                       (events[0]["event_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM workflow_audit WHERE event_id=?",
                       (events[0]["event_id"],))


def test_terminal_run_cannot_receive_late_approval():
    store = WorkflowStore(":memory:")
    definition = store.create_definition(
        tenant_id="tenant-a", actor_id="admin-1", name="Fail then approve",
        steps=[
            {"key": "check", "title": "Check record", "required_capability": "record.check",
             "approval_required": False, "max_attempts": 1},
            {"key": "release", "title": "Release record", "required_capability": "record.release",
             "approval_required": True, "max_attempts": 1},
        ],
    )
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="terminal-approval",
    )
    _grant(store, "worker", "record.check")
    claimed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="check",
    )
    failed = store.complete_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="check",
        expected_version=claimed["steps"][0]["version"], success=False, error="validation failed",
    )
    assert failed["status"] == "failed"
    with pytest.raises(ValueError):
        store.approve_step(
            tenant_id="tenant-a", actor_id="approver", run_id=run["run_id"],
            step_key="release", approval_reference="late-approval", expected_version=1,
        )


def test_expired_lease_after_maximum_attempts_fails_run():
    store = WorkflowStore(":memory:")
    definition = store.create_definition(
        tenant_id="tenant-a", actor_id="admin-1", name="One attempt",
        steps=[{"key": "dispatch", "title": "Dispatch task",
                "required_capability": "task.dispatch", "max_attempts": 1}],
    )
    run = store.start_run(
        tenant_id="tenant-a", actor_id="requester", workflow_id=definition["workflow_id"],
        idempotency_key="lease-exhausted",
    )
    _grant(store, "worker", "task.dispatch")
    store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="dispatch",
    )
    with store._connect() as db:
        db.execute("UPDATE workflow_run_steps SET lease_until='2000-01-01T00:00:00Z' WHERE run_id=?",
                   (run["run_id"],))
    failed = store.claim_step(
        tenant_id="tenant-a", actor_id="worker", run_id=run["run_id"], step_key="dispatch",
    )
    assert failed["status"] == "failed"
    assert failed["steps"][0]["status"] == "failed"
