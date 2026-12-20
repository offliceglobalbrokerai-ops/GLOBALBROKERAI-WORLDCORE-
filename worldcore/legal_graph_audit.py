"""Structural audit for the normalized e-Sbírka legal graph.

The audit never invents legal meaning. It checks required source identifiers,
known internal references, and graph integrity while keeping unresolved external
or not-yet-imported references visible as warnings.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any


REQUIRED_FIELDS = {
    "legal_act": ("act_iri", "official_citation", "act_number", "act_year"),
    "act_version": ("act_iri", "version_id"),
    "version_fragment": ("fragment_id",),
    "text_fragment": ("fragment_id",),
    "consolidation_relation": ("relation_id",),
    "act_link": ("link_id",),
    "related_document": ("document_id",),
}


def _walk_iris(value: Any):
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str) and iri.strip():
            yield iri.strip()
        else:
            for child in value.values():
                yield from _walk_iris(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_iris(child)


def audit_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    known_ids = {r.get("source_iri") for r in records if r.get("source_iri")}
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    families: Counter[str] = Counter()

    for record in records:
        source_id = str(record.get("source_iri") or "<missing-source-iri>")
        family = str(record.get("record_family") or "unmapped")
        families[family] += 1
        for field in REQUIRED_FIELDS.get(family, ()):
            value = record.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                issues.append({"source_iri": source_id, "code": "missing_required_field", "field": field})
        if family == "unmapped":
            warnings.append({"source_iri": source_id, "code": "unmapped_record_family", "field": ""})
        for iri in _walk_iris(record.get("references", {})):
            if iri not in known_ids:
                warnings.append({"source_iri": source_id, "code": "unresolved_reference", "field": iri})

    return {
        "records_audited": len(records),
        "families": dict(sorted(families.items())),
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
    return audit_records(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit normalized legal graph integrity")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--source-name")
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.database)
        try:
            result = audit_database(db, args.source_name)
        finally:
            db.close()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["passed"] else 1
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError) as exc:
        print(f"LEGAL_GRAPH_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
