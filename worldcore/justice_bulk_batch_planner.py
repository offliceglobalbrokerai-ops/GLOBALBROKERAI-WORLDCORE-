"""Deterministic planner for bounded local Justice Open Data batches.

This module plans work only. It does not fetch, import, verify or promote decisions.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
import hashlib
import json
from typing import Any

from worldcore.justice_opendata_client import validate_api_uri


class JusticeBulkPlanError(ValueError):
    """Raised when source calendar rows cannot safely form a batch plan."""


def _canonical_sha256(value: Any) -> str:
    try:
        raw = json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise JusticeBulkPlanError("plan input is not canonical JSON") from exc
    return hashlib.sha256(raw).hexdigest()


def plan_bulk_batches(
    days: Iterable[Mapping[str, Any]],
    *,
    target_records_per_batch: int = 5_000,
    source_id: str = "justice.cz",
    adapter_version: str = "justice-opendata-v1",
) -> dict[str, Any]:
    """Group complete publication days into deterministic target-sized batches.

    A publication day is never split by this planner: pagination and its
    terminal empty page remain an indivisible unit. A day larger than the
    target becomes a single oversized batch and is explicitly flagged.
    """
    if type(target_records_per_batch) is not int or target_records_per_batch < 1:
        raise JusticeBulkPlanError("target_records_per_batch must be a positive integer")
    if not isinstance(source_id, str) or not source_id.strip():
        raise JusticeBulkPlanError("source_id must be non-empty text")
    if not isinstance(adapter_version, str) or not adapter_version.strip():
        raise JusticeBulkPlanError("adapter_version must be non-empty text")

    normalized: list[dict[str, Any]] = []
    seen_dates: set[str] = set()
    for row in days:
        if not isinstance(row, Mapping):
            raise JusticeBulkPlanError("each calendar row must be an object")
        day_text = row.get("day")
        try:
            parsed = date.fromisoformat(day_text)
        except (TypeError, ValueError) as exc:
            raise JusticeBulkPlanError("day must be a valid ISO date") from exc
        if row.get("year") != parsed.year or row.get("month") != parsed.month:
            raise JusticeBulkPlanError("day does not match its year/month parent")
        count = row.get("declared_count")
        if type(count) is not int or count < 0:
            raise JusticeBulkPlanError("declared_count must be a non-negative integer")
        uri = validate_api_uri(row.get("source_uri"))
        if day_text in seen_dates:
            raise JusticeBulkPlanError("duplicate calendar day")
        seen_dates.add(day_text)
        normalized.append({
            "year": parsed.year,
            "month": parsed.month,
            "day": day_text,
            "declared_count": count,
            "source_uri": uri,
        })

    normalized.sort(key=lambda item: item["day"])
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_count = 0
    for row in normalized:
        count = row["declared_count"]
        if current and current_count + count > target_records_per_batch:
            groups.append(current)
            current = []
            current_count = 0
        current.append(row)
        current_count += count
        if count > target_records_per_batch:
            groups.append(current)
            current = []
            current_count = 0
    if current:
        groups.append(current)

    batches = []
    for index, group in enumerate(groups, start=1):
        declared = sum(item["declared_count"] for item in group)
        identity = {
            "source_id": source_id,
            "adapter_version": adapter_version,
            "target_records_per_batch": target_records_per_batch,
            "days": group,
        }
        digest = _canonical_sha256(identity)
        batches.append({
            "batch_number": index,
            "batch_id": f"justice-bulk-{digest[:20]}",
            "plan_sha256": digest,
            "start_date": group[0]["day"],
            "end_date": group[-1]["day"],
            "day_count": len(group),
            "source_declared_records": declared,
            "target_records_per_batch": target_records_per_batch,
            "oversized_single_day": len(group) == 1 and declared > target_records_per_batch,
            "days": group,
            "execution_status": "planned_not_fetched",
        })

    return {
        "plan_version": "1.0.0",
        "source_id": source_id,
        "adapter_version": adapter_version,
        "target_records_per_batch": target_records_per_batch,
        "calendar_days": len(normalized),
        "batch_count": len(batches),
        "source_declared_records_total": sum(x["declared_count"] for x in normalized),
        "imported_records": 0,
        "verified_records": 0,
        "batches": batches,
        "execution_status": "plan_only",
    }
