import hashlib

from worldcore.czech_legal_bulk_import import CzechLegalBulkImportEngine
from worldcore.meta_parallel_batch import MetaParallelBatchEngine
from worldcore.meta_parallel_validation import MetaParallelValidationMatrix


def legal_record(number):
    content_hash = hashlib.sha256(f"document-{number}".encode()).hexdigest()
    return {
        "record_id": f"CZ:ACT:{number:06d}",
        "source_ref": "fixture://czech-legal-bulk-test",
        "payload": {
            "legal_document_type": "act",
            "official_identifier": f"{number}/{2026} Sb.",
            "title": f"Fixture legal act {number}",
            "source_id": "fixture-source",
            "published_on": "2026-01-01",
            "effective_from": "2026-02-01",
            "effective_until": None,
            "archive_id": f"archive-{number:06d}",
            "content_sha256": content_hash,
            "rights_status": "permitted",
        },
    }


def make_engine(tmp_path, *, source=None, archive=None, chunk_size=50):
    batch = MetaParallelBatchEngine(
        tmp_path / "batch.db", checkpoint_interval=1000, max_workers=4
    )
    validation = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    loader = CzechLegalBulkImportEngine(
        batch, validation, source_verifier=source, archive_verifier=archive,
        chunk_size=chunk_size, workers=4,
    )
    return loader, batch, validation


def test_ten_thousand_synthetic_records_stream_with_checkpoints(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: True, chunk_size=500
    )
    result = loader.ingest(legal_record(i) for i in range(10_000))
    assert result["received_records"] == 10_000
    assert result["committed_unique_records"] == 10_000
    assert result["rejected_records"] == 0
    assert result["chunks_processed"] == 20
    assert result["checkpoint_verification"]["finding_count"] == 0
    assert batch.status()["committed_unique_records"] == 10_000


def test_missing_source_verifier_fails_closed_and_quarantines(tmp_path):
    loader, _, validation = make_engine(tmp_path)
    result = loader.ingest([legal_record(1)])
    assert result["committed_unique_records"] == 0
    assert result["rejected_records"] == 1
    assert validation.quarantine_status()["quarantined_records"] == 1


def test_unverified_source_is_rejected(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: False, archive=lambda _: True
    )
    result = loader.ingest([legal_record(1)])
    assert result["committed_unique_records"] == 0
    assert result["rejected_records"] == 1
    assert batch.status()["committed_unique_records"] == 0


def test_unverified_archive_is_rejected(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: False
    )
    result = loader.ingest([legal_record(1)])
    assert result["committed_unique_records"] == 0
    assert result["rejected_records"] == 1
    assert batch.status()["committed_unique_records"] == 0


def test_non_permitted_rights_are_rejected(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: True
    )
    record = legal_record(1)
    record["payload"]["rights_status"] = "unknown"
    result = loader.ingest([record])
    assert result["committed_unique_records"] == 0
    assert result["rejected_records"] == 1
    assert batch.status()["committed_unique_records"] == 0


def test_duplicate_replay_does_not_double_count(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: True
    )
    record = legal_record(1)
    first = loader.ingest([record])
    second = loader.ingest([record])
    assert first["committed_unique_records"] == 1
    assert second["duplicate_records"] == 1
    assert batch.status()["committed_unique_records"] == 1


def test_invalid_hash_is_rejected(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: True
    )
    record = legal_record(1)
    record["payload"]["content_sha256"] = "not-a-sha256"
    result = loader.ingest([record])
    assert result["committed_unique_records"] == 0
    assert result["rejected_records"] == 1
    assert batch.status()["committed_unique_records"] == 0


def test_only_czech_jurisdiction_is_loaded(tmp_path):
    loader, batch, _ = make_engine(
        tmp_path, source=lambda _: True, archive=lambda _: True
    )
    record = legal_record(1)
    record["jurisdiction_id"] = "SK"
    result = loader.ingest([record])
    assert result["committed_unique_records"] == 1
    status = batch.status()
    assert {scope["scope_id"] for scope in status["scopes"]
            if scope["scope_type"] == "jurisdiction"} == {"CZ"}


def test_chunk_size_is_bounded(tmp_path):
    batch = MetaParallelBatchEngine(tmp_path / "batch.db")
    validation = MetaParallelValidationMatrix(tmp_path / "quarantine.db")
    try:
        CzechLegalBulkImportEngine(
            batch, validation, chunk_size=1001
        )
    except ValueError as exc:
        assert "chunk_size" in str(exc)
    else:
        raise AssertionError("expected bounded chunk size")
