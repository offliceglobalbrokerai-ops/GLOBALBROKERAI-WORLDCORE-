from concurrent.futures import ThreadPoolExecutor
import pytest

from worldcore.database import TaskQueueFull, TaskStore


def test_task_store_persists_and_reads_tasks(tmp_path) -> None:
    path = tmp_path / "worldcore.sqlite3"
    store = TaskStore(path)
    created = store.create_task(prompt="hello", provider="ollama", model="qwen")
    assert created["status"] == "queued"
    assert created["prompt"] == "hello"

    reopened = TaskStore(path)
    assert reopened.get_task(created["task_id"]) == created
    assert reopened.list_tasks()[0]["task_id"] == created["task_id"]


def test_task_store_returns_none_for_unknown_id(tmp_path) -> None:
    assert TaskStore(tmp_path / "tasks.db").get_task("missing") is None


def test_task_store_claims_and_records_execution_result(tmp_path) -> None:
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    running = store.claim_task(task["task_id"])
    assert running["status"] == "running"
    finished = store.set_task_state(
        task["task_id"], "succeeded", result="hello world",
        lease_token=running["lease_token"],
    )
    assert finished["result"] == "hello world"
    assert store.set_task_state(task["task_id"], "failed", error="late") is None


def test_task_state_cannot_skip_running_or_reopen_terminal_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.set_task_state(task["task_id"], "succeeded", result="skipped")
    running = store.claim_task(task["task_id"])
    assert running["status"] == "running"
    assert store.set_task_state(
        task["task_id"], "succeeded", result="ok",
        lease_token=running["lease_token"],
    )["status"] == "succeeded"
    assert store.claim_task(task["task_id"]) is None


def test_task_store_applies_versioned_migrations_idempotently(tmp_path):
    import sqlite3
    from worldcore.database import TaskStore
    from worldcore.schema_migrations import run_migrations

    path = tmp_path / "schema-migrations.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE tasks (task_id TEXT PRIMARY KEY, prompt TEXT NOT NULL, "
            "provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, "
            "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
        )
    store = TaskStore(path)
    assert run_migrations(path) == []
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
        applied = db.execute(
            "SELECT version FROM worldcore_schema_migrations ORDER BY version"
        ).fetchall()
        scheduler_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='task_scheduler_state'"
        ).fetchone()
        scheduler_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' "
            "AND name='idx_tasks_scope_status'"
        ).fetchone()
        active_scope_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' "
            "AND name='idx_tasks_scope_active'"
        ).fetchone()
        retry_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' "
            "AND name='idx_tasks_due_retries'"
        ).fetchone()
        dead_letter_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='task_dead_letters'"
        ).fetchone()
        dead_letter_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' "
            "AND name='idx_task_dead_letters_scope_failed'"
        ).fetchone()
    assert {
        "result", "error", "updated_at", "tenant_id", "owner_id",
        "lease_token", "lease_expires_at", "attempt_count", "priority",
        "next_attempt_at", "cancel_requested_at", "heartbeat_at",
    } <= columns
    assert applied == [(1,), (5,), (6,), (7,), (8,), (9,)]
    assert scheduler_table is not None
    assert scheduler_index is not None
    assert active_scope_index is not None
    assert retry_index is not None
    assert dead_letter_table is not None
    assert dead_letter_index is not None
    assert store.create_task(
        prompt="migration", provider="local", model="test", owner_id="user-1"
    )["owner_id"] == "user-1"



def test_expired_task_lease_is_recovered_and_fences_old_worker(tmp_path):
    store = TaskStore(tmp_path / "lease-recovery.db")
    task = store.create_task(prompt="recover", provider="local", model="test")
    first = store.claim_task(task["task_id"], lease_seconds=60)
    assert first["attempt_count"] == 1

    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = 0 WHERE task_id = ?",
            (task["task_id"],),
        )

    second = store.claim_task(task["task_id"], lease_seconds=60)
    assert second is not None
    assert second["attempt_count"] == 2
    assert second["lease_token"] != first["lease_token"]
    assert store.set_task_state(
        task["task_id"], "succeeded", result="stale",
        lease_token=first["lease_token"],
    ) is None

    completed = store.set_task_state(
        task["task_id"], "succeeded", result="fresh",
        lease_token=second["lease_token"],
    )
    assert completed["status"] == "succeeded"
    assert completed["result"] == "fresh"
    assert completed["lease_token"] is None


def test_claim_rejects_invalid_lease_duration(tmp_path):
    store = TaskStore(tmp_path / "invalid-lease.db")
    task = store.create_task(prompt="x", provider="local", model="test")
    for value in (0, -1, float("inf"), float("nan"), True, 2_592_001, 10**10000):
        with pytest.raises(ValueError, match="lease_seconds"):
            store.claim_task(task["task_id"], lease_seconds=value)



def test_expired_lease_cannot_complete_even_before_reclaim(tmp_path):
    store = TaskStore(tmp_path / "expired-fence.db")
    task = store.create_task(prompt="x", provider="local", model="test")
    claim = store.claim_task(task["task_id"], lease_seconds=60)
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at = 0 WHERE task_id = ?",
            (task["task_id"],),
        )

    assert store.set_task_state(
        task["task_id"], "succeeded", result="late",
        lease_token=claim["lease_token"],
    ) is None


def test_legacy_running_task_without_lease_is_recovered(tmp_path):
    store = TaskStore(tmp_path / "legacy-running.db")
    task = store.create_task(prompt="x", provider="local", model="test")
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET status = 'running' WHERE task_id = ?",
            (task["task_id"],),
        )

    recovered = store.claim_task(task["task_id"], lease_seconds=60)
    assert recovered is not None
    assert recovered["status"] == "running"
    assert recovered["attempt_count"] == 1
    assert recovered["lease_token"]



def test_concurrent_workers_claim_each_task_only_once(tmp_path):
    store = TaskStore(tmp_path / "concurrent-claims.db")
    for index in range(8):
        store.create_task(
            prompt=f"task-{index}", provider="local", model="test"
        )

    with ThreadPoolExecutor(max_workers=16) as executor:
        claims = list(executor.map(lambda _index: store.claim_task(), range(16)))

    claimed_ids = [
        claim["task_id"] for claim in claims if claim is not None
    ]
    assert len(claimed_ids) == 8
    assert len(set(claimed_ids)) == 8



def test_expired_task_fails_after_maximum_claim_attempts(tmp_path):
    store = TaskStore(tmp_path / "bounded-retries.db")
    task = store.create_task(prompt="retry", provider="local", model="test")

    first = store.claim_task(task["task_id"], lease_seconds=60, max_attempts=2)
    assert first["attempt_count"] == 1
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at=0 WHERE task_id=?",
            (task["task_id"],),
        )

    second = store.claim_task(task["task_id"], lease_seconds=60, max_attempts=2)
    assert second["attempt_count"] == 2
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at=0 WHERE task_id=?",
            (task["task_id"],),
        )

    assert store.claim_task(
        task["task_id"], lease_seconds=60, max_attempts=2
    ) is None
    failed = store.get_task(task["task_id"])
    assert failed["status"] == "failed"
    assert failed["error"] == "LeaseExpiredMaxAttempts"
    assert failed["lease_token"] is None
    assert failed["lease_expires_at"] is None
    assert failed["attempt_count"] == 2


def test_task_claim_order_respects_priority_then_fifo(tmp_path):
    store = TaskStore(tmp_path / "priority.db")
    low = store.create_task(
        prompt="low", provider="local", model="test", priority=-10
    )
    normal = store.create_task(
        prompt="normal", provider="local", model="test", priority=0
    )
    high = store.create_task(
        prompt="high", provider="local", model="test", priority=50
    )

    assert store.claim_task()["task_id"] == high["task_id"]
    assert store.claim_task()["task_id"] == normal["task_id"]
    assert store.claim_task()["task_id"] == low["task_id"]


@pytest.mark.parametrize("priority", [-1001, 1001, True, 1.5, "high"])
def test_create_task_rejects_invalid_priority(tmp_path, priority):
    store = TaskStore(tmp_path / "invalid-priority.db")
    with pytest.raises(ValueError, match="priority"):
        store.create_task(
            prompt="invalid", provider="local", model="test", priority=priority
        )


@pytest.mark.parametrize("attempts", [0, -1, 101, True, 1.5])
def test_claim_rejects_invalid_max_attempts(tmp_path, attempts):
    store = TaskStore(tmp_path / "invalid-max-attempts.db")
    with pytest.raises(ValueError, match="max_attempts"):
        store.claim_task(max_attempts=attempts)



def test_task_queue_quota_isolated_by_account_and_organization(tmp_path):
    store = TaskStore(tmp_path / "queue-quota.db")
    store.create_task(
        prompt="one", provider="local", model="test",
        owner_id="user-a", max_pending_per_scope=2,
    )
    store.create_task(
        prompt="two", provider="local", model="test",
        owner_id="user-a", max_pending_per_scope=2,
    )
    with pytest.raises(TaskQueueFull):
        store.create_task(
            prompt="overflow", provider="local", model="test",
            owner_id="user-a", max_pending_per_scope=2,
        )

    other_account = store.create_task(
        prompt="other", provider="local", model="test",
        owner_id="user-b", max_pending_per_scope=2,
    )
    tenant_task = store.create_task(
        prompt="tenant", provider="local", model="test",
        tenant_id="org-a", owner_id="user-a", max_pending_per_scope=1,
    )
    assert other_account["owner_id"] == "user-b"
    assert tenant_task["tenant_id"] == "org-a"
    with pytest.raises(TaskQueueFull):
        store.create_task(
            prompt="tenant-overflow", provider="local", model="test",
            tenant_id="org-a", owner_id="user-b", max_pending_per_scope=1,
        )


def test_terminal_tasks_do_not_consume_pending_queue_quota(tmp_path):
    store = TaskStore(tmp_path / "queue-quota-terminal.db")
    task = store.create_task(
        prompt="done", provider="local", model="test",
        owner_id="user-a", max_pending_per_scope=1,
    )
    claim = store.claim_task(task["task_id"])
    store.set_task_state(
        task["task_id"], "succeeded", result="ok",
        lease_token=claim["lease_token"],
    )

    next_task = store.create_task(
        prompt="next", provider="local", model="test",
        owner_id="user-a", max_pending_per_scope=1,
    )
    assert next_task["status"] == "queued"


@pytest.mark.parametrize("limit", [0, -1, 10001, True, 1.5])
def test_task_creation_rejects_invalid_queue_quota(tmp_path, limit):
    store = TaskStore(tmp_path / "invalid-queue-quota.db")
    with pytest.raises(ValueError, match="max_pending_per_scope"):
        store.create_task(
            prompt="x", provider="local", model="test",
            max_pending_per_scope=limit,
        )



def test_concurrent_task_creation_cannot_bypass_scope_quota(tmp_path):
    path = tmp_path / "concurrent-queue-quota.db"
    stores = [TaskStore(path), TaskStore(path)]

    def create(index):
        try:
            return stores[index].create_task(
                prompt=f"task-{index}", provider="local", model="test",
                owner_id="same-user", max_pending_per_scope=1,
            )
        except TaskQueueFull:
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(create, range(2)))

    assert sum(result is not None for result in results) == 1
    assert len(stores[0].list_tasks(owner_id="same-user")) == 1



def test_task_scheduler_round_robins_between_accounts_and_preserves_priority(tmp_path):
    store = TaskStore(tmp_path / "fair-scheduler.db")
    a_low = store.create_task(
        prompt="a-low", provider="local", model="test",
        owner_id="account-a", priority=0,
    )
    a_high = store.create_task(
        prompt="a-high", provider="local", model="test",
        owner_id="account-a", priority=50,
    )
    b_task = store.create_task(
        prompt="b", provider="local", model="test",
        owner_id="account-b", priority=0,
    )

    first = store.claim_task(max_running_per_scope=2)
    second = store.claim_task(max_running_per_scope=2)
    third = store.claim_task(max_running_per_scope=2)

    assert first["task_id"] == a_high["task_id"]
    assert second["task_id"] == b_task["task_id"]
    assert third["task_id"] == a_low["task_id"]


def test_task_scheduler_enforces_per_scope_running_limit(tmp_path):
    store = TaskStore(tmp_path / "scope-running-limit.db")
    first = store.create_task(
        prompt="first", provider="local", model="test", owner_id="busy-account"
    )
    second = store.create_task(
        prompt="second", provider="local", model="test", owner_id="busy-account"
    )
    other = store.create_task(
        prompt="other", provider="local", model="test", owner_id="other-account"
    )

    claimed = store.claim_task(max_running_per_scope=1)
    assert claimed["task_id"] == first["task_id"]
    assert store.claim_task(
        second["task_id"], owner_id="busy-account", max_running_per_scope=1
    ) is None
    assert store.claim_task(max_running_per_scope=1)["task_id"] == other["task_id"]


def test_task_scheduler_fair_cursor_survives_store_reopen(tmp_path):
    path = tmp_path / "scheduler-persistence.db"
    store = TaskStore(path)
    a = store.create_task(
        prompt="a", provider="local", model="test", owner_id="a"
    )
    b = store.create_task(
        prompt="b", provider="local", model="test", owner_id="b"
    )
    assert store.claim_task()["task_id"] == a["task_id"]

    reopened = TaskStore(path)
    assert reopened.claim_task()["task_id"] == b["task_id"]


@pytest.mark.parametrize("limit", [0, -1, 65, True, 1.5])
def test_claim_rejects_invalid_per_scope_concurrency_limit(tmp_path, limit):
    store = TaskStore(tmp_path / "invalid-scope-limit.db")
    with pytest.raises(ValueError, match="max_running_per_scope"):
        store.claim_task(max_running_per_scope=limit)



def test_task_scheduler_shares_concurrency_cap_across_organization_members(tmp_path):
    store = TaskStore(tmp_path / "tenant-concurrency.db")
    first = store.create_task(
        prompt="member-a", provider="local", model="test",
        tenant_id="organization-x", owner_id="user-a",
    )
    second = store.create_task(
        prompt="member-b", provider="local", model="test",
        tenant_id="organization-x", owner_id="user-b",
    )
    separate = store.create_task(
        prompt="separate", provider="local", model="test",
        tenant_id="organization-y", owner_id="user-c",
    )

    claimed = store.claim_task(max_running_per_scope=1)
    assert claimed["task_id"] == first["task_id"]
    assert store.claim_task(
        second["task_id"], tenant_id="organization-x", max_running_per_scope=1
    ) is None
    assert store.claim_task(max_running_per_scope=1)["task_id"] == separate["task_id"]



def test_fair_scheduler_migration_is_deferred_until_task_table_exists(tmp_path):
    import sqlite3
    from worldcore.schema_migrations import run_migrations

    path = tmp_path / "deferred-scheduler-migration.db"
    assert run_migrations(path) == []
    TaskStore(path)
    with sqlite3.connect(path) as db:
        versions = db.execute(
            "SELECT version FROM worldcore_schema_migrations ORDER BY version"
        ).fetchall()
        scheduler = db.execute(
            "SELECT last_scope_key FROM task_scheduler_state WHERE singleton_id=1"
        ).fetchone()
    assert versions == [(1,), (5,), (6,), (7,), (8,), (9,)]
    assert scheduler == (None,)



def test_task_retry_is_durable_and_dead_letters_after_attempt_limit(tmp_path):
    store = TaskStore(tmp_path / "durable-retry.db")
    task = store.create_task(
        prompt="retry", provider="local", model="test", owner_id="retry-owner"
    )
    first = store.claim_task(task["task_id"])
    queued = store.retry_task(
        task["task_id"], lease_token=first["lease_token"],
        error_code="ProviderUnavailable", delay_seconds=60, max_attempts=2,
    )
    assert queued["status"] == "queued"
    assert queued["attempt_count"] == 1
    assert queued["next_attempt_at"] is not None
    assert store.claim_task() is None

    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET next_attempt_at=0 WHERE task_id=?",
            (task["task_id"],),
        )
    second = store.claim_task(task["task_id"])
    assert second["attempt_count"] == 2
    failed = store.retry_task(
        task["task_id"], lease_token=second["lease_token"],
        error_code="ProviderUnavailable", delay_seconds=60, max_attempts=2,
    )
    assert failed["status"] == "failed"
    assert failed["error"] == "ProviderUnavailable"
    dead = store.list_dead_letters(owner_id="retry-owner")
    assert len(dead) == 1
    assert dead[0]["task_id"] == task["task_id"]
    assert dead[0]["attempt_count"] == 2


def test_task_heartbeat_is_fenced_by_current_lease(tmp_path):
    store = TaskStore(tmp_path / "heartbeat.db")
    task = store.create_task(prompt="x", provider="local", model="test")
    claimed = store.claim_task(task["task_id"], lease_seconds=10)
    heartbeat = store.heartbeat_task(
        task["task_id"], claimed["lease_token"], lease_seconds=20
    )
    assert heartbeat["heartbeat_at"] is not None
    assert heartbeat["lease_expires_at"] >= claimed["lease_expires_at"]
    assert store.heartbeat_task(task["task_id"], "stale-token") is None


def test_task_cancellation_handles_queued_and_running_states(tmp_path):
    store = TaskStore(tmp_path / "cancellation.db")
    queued = store.create_task(
        prompt="queued", provider="local", model="test", owner_id="cancel-owner"
    )
    cancelled = store.request_task_cancel(
        queued["task_id"], owner_id="cancel-owner"
    )
    assert cancelled["status"] == "failed"
    assert cancelled["error"] == "TaskCancelled"
    assert store.claim_task(queued["task_id"]) is None

    running = store.create_task(
        prompt="running", provider="local", model="test", owner_id="cancel-owner"
    )
    claimed = store.claim_task(running["task_id"])
    requested = store.request_task_cancel(
        running["task_id"], owner_id="cancel-owner"
    )
    assert requested["status"] == "running"
    assert store.is_cancel_requested(running["task_id"], claimed["lease_token"])
    completed = store.set_task_state(
        running["task_id"], "failed", error="TaskCancelled",
        lease_token=claimed["lease_token"],
    )
    assert completed["error"] == "TaskCancelled"
    assert store.list_dead_letters(owner_id="cancel-owner") == []


def test_expired_final_lease_is_recorded_in_dead_letter_queue(tmp_path):
    store = TaskStore(tmp_path / "expired-dead-letter.db")
    task = store.create_task(
        prompt="abandoned", provider="local", model="test", owner_id="expired-owner"
    )
    claimed = store.claim_task(task["task_id"], lease_seconds=10, max_attempts=1)
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at=0 WHERE task_id=?",
            (task["task_id"],),
        )
    assert store.claim_task(task["task_id"], max_attempts=1) is None
    dead = store.list_dead_letters(owner_id="expired-owner")
    assert len(dead) == 1
    assert dead[0]["error_code"] == "LeaseExpiredMaxAttempts"



def test_running_cancellation_survives_worker_crash_and_lease_expiry(tmp_path):
    store = TaskStore(tmp_path / "cancel-expired-lease.db")
    task = store.create_task(
        prompt="cancel after crash", provider="local", model="test",
        owner_id="crashed-owner",
    )
    store.claim_task(task["task_id"], lease_seconds=10)
    requested = store.request_task_cancel(
        task["task_id"], owner_id="crashed-owner"
    )
    assert requested["cancel_requested_at"] is not None
    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_expires_at=0 WHERE task_id=?",
            (task["task_id"],),
        )

    assert store.claim_task() is None
    recovered = store.get_task(task["task_id"], owner_id="crashed-owner")
    assert recovered["status"] == "failed"
    assert recovered["error"] == "TaskCancelled"
    assert store.list_dead_letters(owner_id="crashed-owner") == []
