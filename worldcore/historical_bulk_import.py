"""Streaming JSONL importer for large, source-grounded historical datasets."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

from worldcore.meta_parallel_batch import MetaParallelBatchEngine

MAX_HISTORICAL_IMPORT_RECORDS = 500_000


class HistoricalBulkImportError(ValueError):
    """Raised when an import file or import limit is invalid."""


def iter_historical_jsonl(
    path: str | Path, *, max_records: int = MAX_HISTORICAL_IMPORT_RECORDS
) -> Iterator[dict[str, Any]]:
    """Read JSON Lines incrementally; never load the complete dataset into memory."""
    if not isinstance(max_records, int) or not 1 <= max_records <= MAX_HISTORICAL_IMPORT_RECORDS:
        raise HistoricalBulkImportError(
            f"max_records must be between 1 and {MAX_HISTORICAL_IMPORT_RECORDS}"
        )
    source_path = Path(path)
    count = 0
    with source_path.open("r", encoding="utf-8") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            if not raw_line.strip():
                continue
            count += 1
            if count > max_records:
                raise HistoricalBulkImportError(
                    f"record limit {max_records} exceeded at line {line_number}"
                )
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise HistoricalBulkImportError(
                    f"invalid JSON at line {line_number}: {exc.msg}"
                ) from exc
            if not isinstance(record, dict):
                raise HistoricalBulkImportError(
                    f"line {line_number} must contain a JSON object"
                )
            yield record


def import_historical_jsonl(
    path: str | Path,
    database_path: str | Path,
    *,
    max_records: int = MAX_HISTORICAL_IMPORT_RECORDS,
    checkpoint_interval: int = 1000,
    workers: int = 8,
) -> dict[str, Any]:
    """Import a JSONL file through the durable idempotent batch engine."""
    engine = MetaParallelBatchEngine(
        database_path,
        checkpoint_interval=checkpoint_interval,
        max_workers=workers,
    )
    result = engine.ingest(
        iter_historical_jsonl(path, max_records=max_records),
        workers=workers,
    )
    result["input_format"] = "jsonl"
    result["configured_max_records"] = max_records
    result["historical_sources_verified"] = False
    result["legal_reuse_rights_verified"] = False
    return result
