"""Audit structural completeness of provision and text fragments.

Checks imported source-backed fragment records only. It never creates missing text,
paragaph labels, or legal hierarchy.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

HIERARCHY_RE = re.compile(r"^/[0-9A-Fa-f]+(?:/[0-9A-Fa-f]+)*$")


def _refs(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str) and iri.strip():
            found.append(iri.strip())
        else:
            for child in value.values():
                found.extend(_refs(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_refs(child))
    return found


def audit_provision_structure(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_iri = {
        str(r.get("source_iri")): r for r in records
        if isinstance(r.get("source_iri"), str) and r["source_iri"].strip()
    }
    fragments = [r for r in records if r.get("record_family") == "version_fragment"]
    text_fragments = [r for r in records if r.get("record_family") == "text_fragment"]
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for family, entries in (("version_fragment", fragments), ("text_fragment", text_fragments)):
        seen: dict[str, str] = {}
        for record in entries:
            source_id = str(record.get("source_iri") or "<missing-source-iri>")
            identifier = record.get("fragment_id")
            if identifier is None or (isinstance(identifier, str) and not identifier.strip()):
                issues.append({"source_iri": source_id, "code": "fragment_id_missing", "field": "fragment_id"})
                continue
            key = str(identifier)
            if key in seen and seen[key] != source_id:
                issues.append({
                    "source_iri": source_id,
                    "code": "duplicate_fragment_id_within_family",
                    "field": key,
                })
            else:
                seen[key] = source_id

    for record in fragments:
        source_id = str(record.get("source_iri") or "<missing-source-iri>")
        hierarchy = record.get("hierarchy")
        if not isinstance(hierarchy, str) or not hierarchy.strip():
            warnings.append({"source_iri": source_id, "code": "hierarchy_path_missing", "field": "hierarchy"})
        elif not HIERARCHY_RE.fullmatch(hierarchy):
            issues.append({"source_iri": source_id, "code": "hierarchy_path_malformed", "field": hierarchy})

        text_ids = _refs((record.get("references") or {}).get("text_fragment", []))
        if len(text_ids) != 1:
            issues.append({
                "source_iri": source_id,
                "code": "text_fragment_reference_not_exactly_one",
                "field": str(len(text_ids)),
            })
            continue

        target = by_iri.get(text_ids[0])
        if target is None:
            warnings.append({"source_iri": source_id, "code": "text_fragment_not_imported", "field": text_ids[0]})
            continue
        if target.get("record_family") != "text_fragment":
            issues.append({"source_iri": source_id, "code": "text_fragment_wrong_family", "field": text_ids[0]})
            continue

        text = target.get("text")
        if not isinstance(text, str) or not text.strip():
            issues.append({"source_iri": source_id, "code": "text_fragment_text_empty", "field": text_ids[0]})

    return {
        "version_fragments_audited": len(fragments),
        "text_fragments_audited": len(text_fragments),
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
        "complete_legal_text_proven": False,
    }


def audit_database(db: sqlite3.Connection, source_name: str | None = None) -> dict[str, Any]:
    query = "SELECT mapped_payload_json FROM normalized_legal_record"
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"
    records = [json.loads(row[0]) for row in db.execute(query, params)]
    return audit_provision_structure(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit legal provision fragment structure")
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
        print(f"LEGAL_PROVISION_STRUCTURE_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
