"""Validate source-backed e-Sbírka consolidation instructions.

The module checks the three explicit fragment endpoints and their types. It does
not apply amendment operations or synthesize consolidated legal text.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from worldcore.legal_instruction_catalog import describe_instruction


ENDPOINTS = ("amendment_fragment", "source_fragment", "target_fragment")


def _iris(value: Any) -> list[str]:
    result: list[str] = []
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str) and iri.strip():
            result.append(iri.strip())
        else:
            for child in value.values():
                result.extend(_iris(child))
    elif isinstance(value, list):
        for child in value:
            result.extend(_iris(child))
    return result


def audit_consolidation_relations(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_iri = {
        str(record.get("source_iri")): record
        for record in records
        if isinstance(record.get("source_iri"), str) and record.get("source_iri").strip()
    }
    relations = [r for r in records if r.get("record_family") == "consolidation_relation"]
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for relation in relations:
        source_id = str(relation.get("source_iri") or "<missing-source-iri>")
        refs = relation.get("references") or {}
        resolved: dict[str, list[str]] = {}

        for endpoint in ENDPOINTS:
            ids = _iris(refs.get(endpoint))
            resolved[endpoint] = ids
            if len(ids) != 1:
                issues.append({
                    "source_iri": source_id,
                    "code": "consolidation_endpoint_cardinality",
                    "field": f"{endpoint}: expected exactly one source reference, found {len(ids)}",
                })
                continue
            target = by_iri.get(ids[0])
            if target is None:
                warnings.append({
                    "source_iri": source_id,
                    "code": "consolidation_endpoint_not_imported",
                    "field": f"{endpoint}: {ids[0]}",
                })
            elif target.get("record_family") != "version_fragment":
                issues.append({
                    "source_iri": source_id,
                    "code": "consolidation_endpoint_wrong_family",
                    "field": f"{endpoint}: {ids[0]}",
                })

        effective_from = relation.get("effective_from")
        if not isinstance(effective_from, str) or not effective_from.strip():
            warnings.append({
                "source_iri": source_id,
                "code": "consolidation_effective_date_missing",
                "field": "effective_from",
            })
        instruction = relation.get("instruction_code")
        instruction_info = describe_instruction(instruction)
        if not instruction_info["known"]:
            warnings.append({
                "source_iri": source_id,
                "code": "consolidation_instruction_code_unverified",
                "field": str(instruction or ""),
            })

    return {
        "consolidation_relations_audited": len(relations),
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def audit_database(db: sqlite3.Connection, source_name: str | None = None) -> dict[str, Any]:
    query = "SELECT mapped_payload_json FROM normalized_legal_record"
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"
    records = [json.loads(row[0]) for row in db.execute(query, params)]
    return audit_consolidation_relations(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit e-Sbírka consolidation relations")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--source-name")
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.database)
        try:
            report = audit_database(db, args.source_name)
        finally:
            db.close()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["passed"] else 1
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError) as exc:
        print(f"LEGAL_CONSOLIDATION_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
