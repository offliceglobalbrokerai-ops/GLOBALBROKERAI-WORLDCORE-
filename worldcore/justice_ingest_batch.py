"""Deterministic, dry-run batch accounting for justice.cz daily pages."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from typing import Any

from worldcore.justice_daily_record import JusticeDailyRecordError, map_daily_record


class JusticeIngestBatchError(ValueError):
    """Raised when batch inputs or accounting values are inconsistent."""


def canonical_json_sha256(value: Any) -> str:
    """Hash a stable UTF-8 JSON representation of a source payload."""
    try:
        encoded = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise JusticeIngestBatchError("source record is not canonical JSON") from exc
    return hashlib.sha256(encoded).hexdigest()


def build_dry_run_batch(records: Iterable[Any], *, expected_count: int | None = None
                        ) -> dict[str, Any]:
    """Map and deduplicate one day's records without writing them to storage."""
    if expected_count is not None and (
        type(expected_count) is not int or expected_count < 0
    ):
        raise JusticeIngestBatchError("expected_count must be a non-negative integer")

    mapped: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicates = 0
    retrieved = 0

    for raw in records:
        retrieved += 1
        try:
            fingerprint = canonical_json_sha256(raw)
        except JusticeIngestBatchError as exc:
            quarantined.append({
                "source_fingerprint": None,
                "reason": str(exc),
                "raw_record": repr(raw),
            })
            continue

        if fingerprint in seen:
            duplicates += 1
            continue
        seen.add(fingerprint)

        try:
            if not isinstance(raw, Mapping):
                raise JusticeDailyRecordError("daily decision must be a JSON object")
            item = map_daily_record(raw)
        except (JusticeDailyRecordError, TypeError, ValueError) as exc:
            quarantined.append({
                "source_fingerprint": fingerprint,
                "reason": str(exc),
                "raw_record": raw,
            })
            continue

        item["source_fingerprint_sha256"] = fingerprint
        mapped.append(item)

    rejected = len(quarantined)
    return {
        "batch_status": "dry_run",
        "expected": expected_count,
        "retrieved": retrieved,
        "imported": len(mapped),
        "duplicates": duplicates,
        "rejected": rejected,
        "quarantined": rejected,
        "verified": 0,
        "count_matches_expected": (
            None if expected_count is None else retrieved == expected_count
        ),
        "mapped_records": mapped,
        "quarantine_records": quarantined,
        "persistence_performed": False,
    }


def build_dry_run_day_batch(
    pages: Iterable[tuple[int, Any, list[Any]]], *, expected_count: int | None = None
) -> dict[str, Any]:
    """Combine iter_day_pages output into one audited in-memory dry-run batch.

    Page numbers must be contiguous from zero. Each raw page payload receives
    its own SHA-256 fingerprint. The source payload itself remains available
    in the returned manifest; no disk or network operation is performed.
    """
    flattened: list[Any] = []
    page_manifest: list[dict[str, Any]] = []
    expected_page = 0

    for page_number, raw_payload, records in pages:
        if type(page_number) is not int or page_number != expected_page:
            raise JusticeIngestBatchError("page sequence must be contiguous from zero")
        if not isinstance(records, list):
            raise JusticeIngestBatchError("page records must be a list")
        page_manifest.append({
            "page": page_number,
            "record_count": len(records),
            "payload_sha256": canonical_json_sha256(raw_payload),
        })
        flattened.extend(records)
        expected_page += 1

    batch = build_dry_run_batch(flattened, expected_count=expected_count)
    batch["pages_retrieved"] = len(page_manifest)
    batch["page_manifest"] = page_manifest
    return batch
