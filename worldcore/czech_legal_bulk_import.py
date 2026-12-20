"""Streaming, fail-closed bulk intake for Czech legal metadata.

The loader accepts caller-supplied records only. It does not crawl e-Sbírka,
download documents, authenticate publishers, or decide legal effect. A record
is eligible for the durable META batch only when injected source and archive
verifiers explicitly approve it.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from typing import Any

from worldcore.meta_parallel_batch import MetaParallelBatchEngine
from worldcore.meta_parallel_validation import MetaParallelValidationMatrix


class CzechLegalBulkImportError(ValueError):
    """Raised for invalid Czech bulk-import configuration."""


Verifier = Callable[[dict[str, Any]], bool]


class CzechLegalBulkImportEngine:
    JURISDICTION_ID = "CZ"
    MODULE_ID = "CZ-LEGAL-CORPUS"
    SCHEMA_VERSION = "1.0.0"

    REQUIRED_PAYLOAD_FIELDS = (
        "legal_document_type",
        "official_identifier",
        "title",
        "source_id",
        "published_on",
        "effective_from",
        "archive_id",
        "content_sha256",
        "rights_status",
    )

    def __init__(
        self,
        batch_engine: MetaParallelBatchEngine,
        validation_matrix: MetaParallelValidationMatrix,
        *,
        source_verifier: Verifier | None = None,
        archive_verifier: Verifier | None = None,
        chunk_size: int = 500,
        workers: int = 8,
    ) -> None:
        if not isinstance(chunk_size, int) or not 1 <= chunk_size <= 1000:
            raise CzechLegalBulkImportError("chunk_size must be between 1 and 1000")
        if not isinstance(workers, int) or not 1 <= workers <= 64:
            raise CzechLegalBulkImportError("workers must be between 1 and 64")
        self.batch_engine = batch_engine
        self.validation_matrix = validation_matrix
        self.source_verifier = source_verifier
        self.archive_verifier = archive_verifier
        self.chunk_size = chunk_size
        self.workers = workers

    @staticmethod
    def _chunks(records: Iterable[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
        chunk: list[dict[str, Any]] = []
        for record in records:
            chunk.append(record)
            if len(chunk) == size:
                yield chunk
                chunk = []
        if chunk:
            yield chunk

    def _normalize(self, supplied: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(supplied, dict):
            raise CzechLegalBulkImportError("each input item must be an object")
        payload = supplied.get("payload")
        if not isinstance(payload, dict):
            raise CzechLegalBulkImportError("payload must be an object")
        missing = [field for field in self.REQUIRED_PAYLOAD_FIELDS
                   if field not in payload or payload[field] in (None, "")]
        if missing:
            raise CzechLegalBulkImportError(
                "CZECH_LEGAL_METADATA_MISSING:" + ",".join(missing)
            )
        if payload.get("rights_status") != "permitted":
            raise CzechLegalBulkImportError("COPY_RIGHTS_NOT_CONFIRMED")
        digest = payload.get("content_sha256")
        if (not isinstance(digest, str) or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)):
            raise CzechLegalBulkImportError("INVALID_ARCHIVE_CONTENT_SHA256")
        published = payload.get("published_on")
        effective = payload.get("effective_from")
        if not isinstance(published, str) or not isinstance(effective, str):
            raise CzechLegalBulkImportError("PUBLICATION_AND_EFFECTIVE_DATES_REQUIRED")
        source_ref = supplied.get("source_ref")
        if not isinstance(source_ref, str) or not source_ref.strip():
            raise CzechLegalBulkImportError("OFFICIAL_SOURCE_REFERENCE_REQUIRED")
        return {
            "record_id": supplied.get("record_id"),
            "jurisdiction_id": self.JURISDICTION_ID,
            "module_id": self.MODULE_ID,
            "schema_version": self.SCHEMA_VERSION,
            "source_ref": source_ref,
            "payload": payload,
        }

    def _verify_external_evidence(self, record: dict[str, Any]) -> None:
        if self.source_verifier is None or self.archive_verifier is None:
            raise CzechLegalBulkImportError(
                "SOURCE_AND_ARCHIVE_VERIFIERS_REQUIRED_FAIL_CLOSED"
            )
        if self.source_verifier(record) is not True:
            raise CzechLegalBulkImportError("OFFICIAL_SOURCE_NOT_VERIFIED")
        if self.archive_verifier(record) is not True:
            raise CzechLegalBulkImportError("ARCHIVE_BYTES_NOT_VERIFIED")

    def ingest(self, records: Iterable[dict[str, Any]]) -> dict[str, Any]:
        totals = {
            "received_records": 0,
            "metadata_valid_records": 0,
            "source_verified_records": 0,
            "committed_unique_records": 0,
            "duplicate_records": 0,
            "rejected_records": 0,
            "quarantined_records": 0,
            "checkpoints_created": 0,
            "chunks_processed": 0,
        }
        errors: list[dict[str, str]] = []
        for chunk in self._chunks(records, self.chunk_size):
            totals["chunks_processed"] += 1
            totals["received_records"] += len(chunk)
            accepted: list[dict[str, Any]] = []
            for supplied in chunk:
                record: dict[str, Any] | None = None
                try:
                    record = self._normalize(supplied)
                    report = self.validation_matrix.validate(record)
                    if not report["valid"]:
                        raise CzechLegalBulkImportError(
                            "META_VALIDATION_FAILED:" + ",".join(
                                item["code"] for item in report["findings"]
                            )
                        )
                    totals["metadata_valid_records"] += 1
                    self._verify_external_evidence(record)
                    totals["source_verified_records"] += 1
                    accepted.append(record)
                except Exception as exc:
                    totals["rejected_records"] += 1
                    detail = str(exc)[:1000]
                    record_for_quarantine = record if record is not None else supplied
                    findings = [{"code": detail.split(":", 1)[0],
                                 "field": "$", "detail": detail}]
                    try:
                        stored = self.validation_matrix.quarantine(
                            record_for_quarantine, findings
                        )
                        totals["quarantined_records"] += 1
                        quarantine_id = stored["record_id"]
                    except Exception as quarantine_exc:
                        quarantine_id = ""
                        errors.append({
                            "code": "QUARANTINE_WRITE_FAILED",
                            "detail": str(quarantine_exc)[:1000],
                        })
                    errors.append({
                        "code": "CZECH_LEGAL_RECORD_REJECTED",
                        "detail": detail,
                        "record_id": str(
                            record_for_quarantine.get("record_id", "")
                            if isinstance(record_for_quarantine, dict) else ""
                        ),
                        "quarantine_record_id": quarantine_id,
                    })
            if accepted:
                result = self.batch_engine.ingest(accepted, workers=self.workers)
                totals["committed_unique_records"] += result["committed_unique_records"]
                totals["duplicate_records"] += result["duplicate_records"]
                totals["rejected_records"] += result["rejected_records"]
                totals["checkpoints_created"] += result["checkpoints_created"]
                errors.extend(result["errors"])
        batch_status = self.batch_engine.status()
        checkpoint_status = self.batch_engine.verify_checkpoints()
        return {
            **totals,
            "batch_status": batch_status,
            "checkpoint_verification": checkpoint_status,
            "source_authenticity_verified": False,
            "legal_content_verified": False,
            "legal_coverage_complete": False,
            "actual_legal_records_are_caller_supplied": True,
            "errors": errors,
        }
