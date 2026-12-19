import pytest

from worldcore.database import TaskStore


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
    finished = store.set_task_state(task["task_id"], "succeeded", result="hello world")
    assert finished["result"] == "hello world"
    assert store.set_task_state(task["task_id"], "failed", error="late") is None


def test_task_state_cannot_skip_running_or_reopen_terminal_task(tmp_path):
    store = TaskStore(tmp_path / "tasks.db")
    task = store.create_task(prompt="hello", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.set_task_state(task["task_id"], "succeeded", result="skipped")
    assert store.claim_task(task["task_id"])["status"] == "running"
    assert store.set_task_state(task["task_id"], "succeeded", result="ok")["status"] == "succeeded"
    assert store.claim_task(task["task_id"]) is None


def test_task_lease_reclaims_expired_work_and_rejects_stale_owner(tmp_path) -> None:
    store = TaskStore(tmp_path / "leases.db")
    task = store.create_task(prompt="lease", provider="ollama", model="qwen")
    first = store.claim_task(task["task_id"], worker_id="worker-a")
    assert first["attempts"] == 1
    assert first["lease_owner"] == "worker-a"

    with store._connect() as connection:
        connection.execute(
            "UPDATE tasks SET lease_until='2000-01-01T00:00:00.000Z' WHERE task_id=?",
            (task["task_id"],),
        )

    second = store.claim_task(task["task_id"], worker_id="worker-b")
    assert second["attempts"] == 2
    assert second["lease_owner"] == "worker-b"
    assert store.set_task_state(
        task["task_id"], "succeeded", result="stale", worker_id="worker-a"
    ) is None
    finished = store.set_task_state(
        task["task_id"], "succeeded", result="fresh", worker_id="worker-b"
    )
    assert finished["result"] == "fresh"
    assert finished["lease_owner"] is None
    assert finished["lease_until"] is None


def test_task_lease_renewal_requires_current_unexpired_owner(tmp_path) -> None:
    store = TaskStore(tmp_path / "renew.db")
    task = store.create_task(prompt="renew", provider="ollama", model="qwen")
    claimed = store.claim_task(task["task_id"], worker_id="worker-a")
    assert store.renew_task_lease(
        task["task_id"], worker_id="worker-b"
    ) is None
    renewed = store.renew_task_lease(
        task["task_id"], worker_id="worker-a", lease_seconds=120
    )
    assert renewed["lease_until"] > claimed["lease_until"]


def test_task_lease_exhaustion_marks_task_failed(tmp_path) -> None:
    store = TaskStore(tmp_path / "exhaustion.db")
    task = store.create_task(prompt="retry", provider="ollama", model="qwen")
    for attempt in range(3):
        claimed = store.claim_task(task["task_id"], worker_id=f"worker-{attempt}")
        assert claimed["attempts"] == attempt + 1
        with store._connect() as connection:
            connection.execute(
                "UPDATE tasks SET lease_until='2000-01-01T00:00:00.000Z' WHERE task_id=?",
                (task["task_id"],),
            )
    assert store.claim_task(task["task_id"], worker_id="worker-final") is None
    failed = store.get_task(task["task_id"])
    assert failed["status"] == "failed"
    assert failed["error"] == "LeaseExpiredMaxAttempts"
    assert failed["attempts"] == 3


def test_task_lease_rejects_invalid_parameters(tmp_path) -> None:
    store = TaskStore(tmp_path / "validation.db")
    task = store.create_task(prompt="validate", provider="ollama", model="qwen")
    with pytest.raises(ValueError):
        store.claim_task(task["task_id"], worker_id=" bad ")
    with pytest.raises(ValueError):
        store.claim_task(task["task_id"], lease_seconds=1)


def test_two_workers_cannot_claim_the_same_queued_task(tmp_path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    store = TaskStore(tmp_path / "concurrent-claims.db")
    task = store.create_task(prompt="race", provider="ollama", model="qwen")

    def claim(worker_id: str):
        return store.claim_task(task["task_id"], worker_id=worker_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(claim, ("worker-a", "worker-b")))

    winners = [result for result in results if result is not None]
    assert len(winners) == 1
    assert winners[0]["attempts"] == 1


def test_pre_lease_running_task_is_migrated_and_reclaimable(tmp_path) -> None:
    import sqlite3

    path = tmp_path / "legacy-tasks.db"
    with sqlite3.connect(path) as connection:
        connection.execute(
            """CREATE TABLE tasks (
                task_id TEXT PRIMARY KEY, prompt TEXT NOT NULL, provider TEXT NOT NULL,
                model TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('queued','running','succeeded','failed')),
                result TEXT, error TEXT,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
            )"""
        )
        connection.execute(
            "INSERT INTO tasks(task_id,prompt,provider,model,status) VALUES('legacy','p','ollama','qwen','running')"
        )

    store = TaskStore(path)
    reclaimed = store.claim_task("legacy", worker_id="recovery-worker")
    assert reclaimed["attempts"] == 2
    assert reclaimed["lease_owner"] == "recovery-worker"
