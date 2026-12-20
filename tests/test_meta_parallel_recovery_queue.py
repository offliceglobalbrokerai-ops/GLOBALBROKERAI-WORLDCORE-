from datetime import datetime, timedelta, timezone

import pytest

from worldcore.meta_parallel_recovery_queue import (
    MetaParallelRecoveryQueue,
    MetaQueueError,
)


def test_enqueue_is_idempotent_and_conflicts_are_rejected(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    assert queue.enqueue("j1", "CZ:JUR-005", {"n": 1})["created"] is True
    assert queue.enqueue("j1", "CZ:JUR-005", {"n": 1})["created"] is False
    with pytest.raises(MetaQueueError, match="JOB_ID_CONFLICT"):
        queue.enqueue("j1", "CZ:JUR-005", {"n": 2})
    assert queue.status()["total"] == 1


def test_claim_complete_and_worker_ownership(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1})
    claimed = queue.claim_next("worker-A")
    assert claimed["attempts"] == 1
    assert queue.complete("j1", "worker-B") is False
    assert queue.complete("j1", "worker-A") is True
    assert queue.status()["completed"] == 1


def test_retry_then_dead_letter_after_attempt_limit(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db", max_attempts=2)
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1}, available_at=now)
    queue.claim_next("worker-A", now=now)
    assert queue.fail("j1", "worker-A", "temporary", now=now) == "queued"
    queue.claim_next("worker-A", now=now)
    assert queue.fail("j1", "worker-A", "permanent", now=now) == "dead_letter"
    assert queue.status()["dead_letter"] == 1


def test_expired_lease_is_requeued_and_can_be_reclaimed(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1}, available_at=now)
    queue.claim_next("worker-A", lease_seconds=10, now=now)
    recovered = queue.recover_expired(now=now + timedelta(seconds=11))
    assert recovered == {"requeued": 1, "dead_letter": 0}
    assert queue.claim_next("worker-B", now=now + timedelta(seconds=11))["job_id"] == "j1"


def test_expired_lease_at_attempt_limit_goes_to_dead_letter(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db", max_attempts=1)
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1}, available_at=now)
    queue.claim_next("worker-A", lease_seconds=1, now=now)
    recovered = queue.recover_expired(now=now + timedelta(seconds=2))
    assert recovered == {"requeued": 0, "dead_letter": 1}


def test_partition_filter_and_delayed_availability(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1}, available_at=now + timedelta(hours=1))
    queue.enqueue("j2", "SK:JUR-005", {"n": 2}, available_at=now)
    assert queue.claim_next("worker-A", now=now, partition_key="CZ:JUR-005") is None
    assert queue.claim_next("worker-A", now=now, partition_key="SK:JUR-005")["job_id"] == "j2"


def test_enqueue_many_quarantines_invalid_rows(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    result = queue.enqueue_many([
        {"job_id": "ok", "partition_key": "CZ:JUR-005", "payload": {"n": 1}},
        {"job_id": "", "partition_key": "CZ:JUR-005", "payload": {"n": 2}},
    ])
    assert result == {"created": 1, "duplicates": 0, "rejected": 1}


def test_invalid_payload_and_unaware_time_are_rejected(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    with pytest.raises(MetaQueueError):
        queue.enqueue("bad", "CZ:JUR-005", {"bad": float("nan")})
    with pytest.raises(MetaQueueError):
        queue.enqueue("bad-time", "CZ:JUR-005", {"n": 1},
                      available_at=datetime(2026, 12, 20))


def test_wrong_worker_cannot_fail_job(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    queue.enqueue("j1", "CZ:JUR-005", {"n": 1})
    queue.claim_next("worker-A")
    with pytest.raises(MetaQueueError, match="JOB_NOT_OWNED_BY_WORKER"):
        queue.fail("j1", "worker-B", "nope")
