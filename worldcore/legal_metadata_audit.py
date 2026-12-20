"""Audit source-backed legal-act metadata and temporal fields.

This is a technical integrity check. It does not infer legal effect or fill gaps.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path
from typing import Any

DATE_FIELDS = (
    "approval_date", "effective_from", "effective_to",
    "valid_from", "valid_to", "repeal_date",
)
DATE_RE = re.compile(r"^\\d{4}-\\d{2}-\\d{2}$")


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def audit_metadata(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_iri = {
        str(r.get("source_iri")): r for r in records
        if isinstance(r.get("source_iri"), str) and r["source_iri"].strip()
    }
    metadata_records = [r for r in records if r.get("record_family") == "legal_act_metadata"]
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    seen_metadata_ids: dict[str, str] = {}

    for record in metadata_records:
        source_id = str(record.get("source_iri") or "<missing-source-iri>")
        metadata_id = record.get("metadata_id")
        if metadata_id is None or (isinstance(metadata_id, str) and not metadata_id.strip()):
            issues.append({"source_iri": source_id, "code": "metadata_id_missing", "field": "metadata_id"})
        else:
            key = str(metadata_id)
            previous = seen_metadata_ids.get(key)
            if previous is not None and previous != source_id:
                issues.append({"source_iri": source_id, "code": "duplicate_metadata_id", "field": key})
            else:
                seen_metadata_ids[key] = source_id

        act_iri = record.get("act_iri")
        if not isinstance(act_iri, str) or not act_iri.strip():
            issues.append({"source_iri": source_id, "code": "metadata_act_iri_missing", "field": "act_iri"})
        else:
            act = by_iri.get(act_iri)
            if act is None:
                warnings.append({"source_iri": source_id, "code": "metadata_act_not_imported", "field": act_iri})
            elif act.get("record_family") != "legal_act":
                issues.append({"source_iri": source_id, "code": "metadata_act_wrong_family", "field": act_iri})

        for field in DATE_FIELDS:
            value = record.get(field)
            if value is not None and value != "" and not _valid_date(value):
                issues.append({"source_iri": source_id, "code": "metadata_date_invalid", "field": field})

        for start_field, end_field in (
            ("effective_from", "effective_to"),
            ("valid_from", "valid_to"),
        ):
            start, end = record.get(start_field), record.get(end_field)
            if _valid_date(start) and _valid_date(end) and end <= start:
                issues.append({
                    "source_iri": source_id,
                    "code": "metadata_date_interval_invalid",
                    "field": f"{start_field}/{end_field}",
                })

        for field in ("official_citation", "title"):
            value = record.get(field)
            if not isinstance(value, str) or not value.strip():
                warnings.append({"source_iri": source_id, "code": "metadata_display_field_missing", "field": field})

        if not record.get("eli"):
            warnings.append({"source_iri": source_id, "code": "metadata_eli_missing", "field": "eli"})

    return {
        "metadata_records_audited": len(metadata_records),
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
        "legal_completeness_proven": False,
    }


def audit_database(db: sqlite3.Connection, source_name: str | None = None) -> dict[str, Any]:
    query = "SELECT mapped_payload_json FROM normalized_legal_record"
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"
    records = [json.loads(row[0]) for row in db.execute(query, params)]
    return audit_metadata(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit e-Sbírka legal-act metadata")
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
        print(f"LEGAL_METADATA_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
