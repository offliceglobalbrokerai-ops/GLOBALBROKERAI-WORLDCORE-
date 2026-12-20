"""Build a non-executing, provenance-preserving plan for legal text reconstruction.

This module never edits or assembles legal text. It only emits a review plan when
source references, instruction vocabulary and effective dates are unambiguous.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from worldcore.legal_instruction_catalog import describe_instruction


ENDPOINTS = ("amendment_fragment", "source_fragment", "target_fragment")


def _single_iri(value: Any) -> str | None:
    if not isinstance(value, list) or len(value) != 1:
        return None
    item = value[0]
    if not isinstance(item, dict):
        return None
    iri = item.get("iri")
    return iri.strip() if isinstance(iri, str) and iri.strip() else None


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def build_reconstruction_plan(
    records: list[dict[str, Any]], *, on_date: str
) -> dict[str, Any]:
    """Describe source-backed amendment steps applicable on a requested date."""
    if not _valid_date(on_date):
        raise ValueError("on_date must be a real ISO calendar date (YYYY-MM-DD)")

    by_iri = {
        record.get("source_iri"): record
        for record in records
        if isinstance(record.get("source_iri"), str) and record.get("source_iri").strip()
    }
    steps: list[dict[str, Any]] = []
    blockers: list[dict[str, str]] = []

    for relation in records:
        if relation.get("record_family") != "consolidation_relation":
            continue
        relation_iri = str(relation.get("source_iri") or "<missing-source-iri>")
        effective = relation.get("effective_from")
        if not _valid_date(effective):
            blockers.append({
                "source_iri": relation_iri,
                "code": "invalid_or_missing_effective_date",
            })
            continue
        if effective > on_date:
            continue

        instruction = describe_instruction(relation.get("instruction_code"))
        if not instruction["known"]:
            blockers.append({
                "source_iri": relation_iri,
                "code": "instruction_not_in_verified_catalog",
            })
            continue

        endpoint_ids = {
            endpoint: _single_iri((relation.get("references") or {}).get(endpoint))
            for endpoint in ENDPOINTS
        }
        missing = [key for key, value in endpoint_ids.items() if value is None]
        if missing:
            blockers.append({
                "source_iri": relation_iri,
                "code": "endpoint_missing_or_ambiguous:" + ",".join(missing),
            })
            continue

        wrong_family = [
            endpoint for endpoint in ENDPOINTS
            if endpoint_ids[endpoint] not in by_iri
            or by_iri[endpoint_ids[endpoint]].get("record_family") != "version_fragment"
        ]
        if wrong_family:
            blockers.append({
                "source_iri": relation_iri,
                "code": "endpoint_not_resolved_to_version_fragment:" + ",".join(wrong_family),
            })
            continue

        steps.append({
            "source_iri": relation_iri,
            "effective_from": effective,
            "instruction_code": instruction["code"],
            "operation_class": instruction["operation_class"],
            "amendment_fragment_iri": endpoint_ids["amendment_fragment"],
            "source_fragment_iri": endpoint_ids["source_fragment"],
            "target_fragment_iri": endpoint_ids["target_fragment"],
            "execution_allowed": False,
        })

    steps.sort(key=lambda item: (item["effective_from"], item["source_iri"]))
    return {
        "requested_date": on_date,
        "steps": steps,
        "blockers": blockers,
        "step_count": len(steps),
        "blocker_count": len(blockers),
        "ready_for_human_review": bool(steps) and not blockers,
        "text_assembled": False,
        "automatic_execution": False,
    }
