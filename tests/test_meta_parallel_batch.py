import pytest

from worldcore.meta_parallel_batch import MetaBatchError, MetaParallelBatchEngine


def record(number, jurisdiction="CZ", module="JUR-005"):
    return {
        "record_id": f"meta-{number:05d}",
        "jurisdiction_id": jurisdiction,
        "module_id": module,
        "schema_version": "1.0.0",
        "source_ref": "fixture://synthetic-test-record",
        "payload": {"sequence": number, "fixture": True},
    }


def test_ten_thousand_records_ingest_with_checkpoints():
    engine = MetaParallelBatchEngine(
        ":memory:", checkpoint_interval=1000, max_workers=12
    )
    result = engine.ingest((record(i) for i in range(10_000)), workers=12)
    assert result["committed_unique_records"] == 10_000
    assert result["duplicate_records"] == 0
    assert result["rejected_records"] == 0
    assert result["checkpoints_created"] == 40
    status = engine.status()
    assert status["committed_unique_records"] == 10_000
    assert status["checkpoint_count"] == 40


def test_replay_does_not_double_count_records():
    engine = MetaParallelBatchEngine(":memory:", checkpoint_interval=2)
    items = [record(1), record(2)]
    first = engine.ingest(items)
    second = engine.ingest(items)
    assert first["committed_unique_records"] == 2
    assert second["committed_unique_records"] == 0
    assert second["duplicate_records"] == 2
    assert engine.status()["committed_unique_records"] == 2


def test_same_id_with_different_content_is_rejected():
    engine = MetaParallelBatchEngine(":memory:")
    engine.ingest([record(1)])
    changed = record(1)
    changed["payload"] = {"sequence": 999}
    result = engine.ingest([changed])
    assert result["rejected_records"] == 1
    assert result["committed_unique_records"] == 0


def test_invalid_record_is_quarantined():
    engine = MetaParallelBatchEngine(":memory:")
    result = engine.ingest([{"record_id": "bad"}])
    assert result["rejected_records"] == 1
    assert result["committed_unique_records"] == 0


def test_parallel_duplicate_ids_in_same_batch_count_once():
    engine = MetaParallelBatchEngine(":memory:")
    result = engine.ingest([record(1), record(1)], workers=2)
    assert result["committed_unique_records"] == 1
    assert result["duplicate_records"] == 1


def test_checkpoint_chain_and_hash_verification():
    engine = MetaParallelBatchEngine(":memory:", checkpoint_interval=2)
    engine.ingest([record(1), record(2), record(3), record(4)])
    report = engine.verify_checkpoints()
    assert report["checkpoint_integrity_verified"] is True
    assert report["finding_count"] == 0


def test_checkpoint_scopes_are_separate():
    engine = MetaParallelBatchEngine(":memory:", checkpoint_interval=2)
    engine.ingest([
        record(1, "CZ", "JUR-001"),
        record(2, "CZ", "JUR-001"),
        record(3, "SK", "JUR-001"),
        record(4, "SK", "JUR-002"),
    ])
    scopes = {
        (item["scope_type"], item["scope_id"]): item
        for item in engine.status()["scopes"]
    }
    assert scopes[("jurisdiction", "CZ")]["committed_unique"] == 2
    assert scopes[("jurisdiction", "SK")]["committed_unique"] == 2
    assert scopes[("global", "GLOBAL")]["committed_unique"] == 4


def test_worker_limit_is_enforced():
    with pytest.raises(MetaBatchError):
        MetaParallelBatchEngine(":memory:", max_workers=65)


def test_checkpoint_verification_reports_empty_as_unverified():
    engine = MetaParallelBatchEngine(":memory:")
    assert engine.verify_checkpoints()["checkpoint_integrity_verified"] is False
