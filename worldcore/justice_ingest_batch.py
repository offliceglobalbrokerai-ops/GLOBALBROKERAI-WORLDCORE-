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
