from worldcore.meta_parallel_batch import MetaParallelBatchEngine
from worldcore.meta_parallel_recovery_queue import MetaParallelRecoveryQueue
from worldcore.meta_parallel_validation import MetaParallelValidationMatrix
from worldcore.meta_queue_batch_integration import MetaQueueBatchIntegration


def legal_meta_record(number):
    return {
        "record_id": f"legal-meta-{number:05d}",
        "jurisdiction_id": "CZ",
        "module_id": "JUR-005",
        "schema_version": "1.0.0",
        "source_ref": "fixture://queue-integration-test",
        "payload": {"sequence": number, "fixture": True},
    }


def test_queue_jobs_commit_into_batch_and_acknowledge(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    batch = MetaParallelBatchEngine(
        tmp_path / "batch.db", checkpoint_interval=2, max_workers=2
    )
    for number in range(5):
        queue.enqueue(f"job-{number}", "CZ:JUR-005", legal_meta_record(number))
    integration = MetaQueueBatchIntegration(\n        queue, batch, workers=3,\n        validator=MetaParallelValidationMatrix(tmp_path / "validation.db"),\n    )\n    result = integration.drain(max_jobs=10)
    assert result["processed_jobs"] == 5
    assert result["outcomes"] == {"committed": 5}
    assert result["queue_status"]["completed"] == 5
    assert result["batch_status"]["committed_unique_records"] == 5
    assert result["checkpoint_verification"]["finding_count"] == 0


def test_replayed_queue_job_does_not_double_count_batch_record(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    batch = MetaParallelBatchEngine(tmp_path / "batch.db", checkpoint_interval=2)
    record = legal_meta_record(1)
    batch.ingest([record])
    queue.enqueue("replay-job", "CZ:JUR-005", record)
    result = MetaQueueBatchIntegration(\n        queue, batch, workers=1,\n        validator=MetaParallelValidationMatrix(tmp_path / "validation.db"),\n    ).drain()\n    assert result["outcomes"] == {"duplicate_replay": 1}
    assert result["batch_status"]["committed_unique_records"] == 1
    assert result["queue_status"]["completed"] == 1


def test_invalid_queue_payload_is_retried_not_acknowledged(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db", max_attempts=1)
    batch = MetaParallelBatchEngine(tmp_path / "batch.db")
    queue.enqueue("bad-job", "CZ:JUR-005", {"not": "a batch record"})
    result = MetaQueueBatchIntegration(\n        queue, batch, workers=1,\n        validator=MetaParallelValidationMatrix(tmp_path / "validation.db"),\n    ).drain()\n    assert result["processed_jobs"] == 1\n    assert result["outcomes"] == {"quarantined": 1}\n    assert result["queue_status"]["dead_letter"] == 1\n    assert result["quarantine_status"]["quarantined_records"] == 1\n    assert result["batch_status"]["committed_unique_records"] == 0\n

def test_drain_limit_leaves_remaining_jobs_queued(tmp_path):
    queue = MetaParallelRecoveryQueue(tmp_path / "queue.db")
    batch = MetaParallelBatchEngine(tmp_path / "batch.db")
    for number in range(4):
        queue.enqueue(f"job-{number}", "CZ:JUR-005", legal_meta_record(number))
    result = MetaQueueBatchIntegration(\n        queue, batch, workers=2,\n        validator=MetaParallelValidationMatrix(tmp_path / "validation.db"),\n    ).drain(max_jobs=2)\n    assert result["processed_jobs"] == 2
    assert result["queue_status"]["completed"] == 2
    assert result["queue_status"]["queued"] == 2
