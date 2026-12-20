"""Build a non-executing plan for source-backed legal reconstruction."""
from __future__ import annotations

from datetime import date
from typing import Any

from worldcore.legal_instruction_catalog import describe_instruction

ENDPOINTS = ("amendment_fragment", "source_fragment", "target_fragment")


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _single_iri(value: Any) -> str | None:
    if not isinstance(value, list) or len(value) != 1 or not isinstance(value[0], dict):
        return None
    iri = value[0].get("iri")
    return iri.strip() if isinstance(iri, str) and iri.strip() else None


def build_reconstruction_plan(
    records: list[dict[str, Any]], *, on_date: str
) -> dict[str, Any]:
    """Return deterministic review steps; never apply instructions or change text."""
    if not _valid_date(on_date):
        raise ValueError("on_date must be a real ISO calendar date (YYYY-MM-DD)")

    by_iri = {
        record["source_iri"]: record
        for record in records
        if isinstance(record.get("source_iri"), str) and record["source_iri"].strip()
    }
    steps: list[dict[str, Any]] = []
    blockers: list[dict[str, str]] = []

    for relation in records:
        if relation.get("record_family") != "consolidation_relation":
            continue
        relation_iri = str(relation.get("source_iri") or "<missing-source-iri>")
        effective = relation.get("effective_from")
        if not _valid_date(effective):
            blockers.append({"source_iri": relation_iri, "code": "invalid_or_missing_effective_date"})
            continue
        if effective > on_date:
            continue

        instruction = describe_instruction(relation.get("instruction_code"))
        if not instruction["known"]:
            blockers.append({"source_iri": relation_iri, "code": "instruction_not_in_verified_catalog"})
            continue

        refs = relation.get("references") or {}
        ids = {key: _single_iri(refs.get(key)) for key in ENDPOINTS}
        missing = [key for key, value in ids.items() if value is None]
        if missing:
            blockers.append({
                "source_iri": relation_iri,
                "code": "endpoint_missing_or_ambiguous:" + ",".join(missing),
            })
            continue

        unresolved = [
            key for key, iri in ids.items()
            if iri not in by_iri or by_iri[iri].get("record_family") != "version_fragment"
        ]
        if unresolved:
            blockers.append({
                "source_iri": relation_iri,
                "code": "endpoint_not_resolved_to_version_fragment:" + ",".join(unresolved),
            })
            continue

        steps.append({
            "source_iri": relation_iri,
            "effective_from": effective,
            "instruction_code": instruction["code"],
            "operation_class": instruction["operation_class"],
            "amendment_fragment_iri": ids["amendment_fragment"],
            "source_fragment_iri": ids["source_fragment"],
            "target_fragment_iri": ids["target_fragment"],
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
