"""Read-only audit of legal document and binary-asset references in mapped records."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any


DOCUMENT_FAMILIES = {"act_version", "version_fragment", "text_fragment", "related_document"}


def _iri_refs(value: Any):
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str) and iri.strip():
            yield iri.strip()
        else:
            for child in value.values():
                yield from _iri_refs(child)
    elif isinstance(value, list):
        for child in value:
            yield from _iri_refs(child)


def audit_document_assets(records: list[dict[str, Any]]) -> dict[str, Any]:
    known_iris = {
        str(record.get("source_iri"))
        for record in records
        if isinstance(record.get("source_iri"), str) and record.get("source_iri").strip()
    }
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    family_counts: Counter[str] = Counter()
    document_ids: Counter[str] = Counter()
    binary_reference_count = 0
    related_document_count = 0

    for record in records:
        source_iri = str(record.get("source_iri") or "<missing-source-iri>")
        family = str(record.get("record_family") or "unmapped")
        family_counts[family] += 1
        if family not in DOCUMENT_FAMILIES:
            continue

        document_id = record.get("document_id")
        if document_id is not None and str(document_id).strip():
            document_ids[str(document_id)] += 1

        if family in {"act_version", "version_fragment"} and (
            document_id is None or not str(document_id).strip()
        ):
            warnings.append({
                "source_iri": source_iri,
                "code": "document_id_missing",
                "field": "document_id",
            })

        if family == "related_document":
            related_document_count += 1
            if record.get("document_id") is None or not str(record.get("document_id")).strip():
                issues.append({
                    "source_iri": source_iri,
                    "code": "related_document_id_missing",
                    "field": "document_id",
                })
            if record.get("document_content_id") is None or not str(record.get("document_content_id")).strip():
                warnings.append({
                    "source_iri": source_iri,
                    "code": "document_content_id_missing",
                    "field": "document_content_id",
                })
            if record.get("document_title") is None or not str(record.get("document_title")).strip():
                warnings.append({
                    "source_iri": source_iri,
                    "code": "document_title_missing",
                    "field": "document_title",
                })

        refs = record.get("references") or {}
        binary_refs = refs.get("binary_files", []) if isinstance(refs, dict) else []
        for iri in _iri_refs(binary_refs):
            binary_reference_count += 1
            if iri not in known_iris:
                warnings.append({
                    "source_iri": source_iri,
                    "code": "binary_file_reference_unresolved",
                    "field": iri,
                })

        if family == "text_fragment" and not isinstance(record.get("text"), str):
            warnings.append({
                "source_iri": source_iri,
                "code": "text_fragment_text_not_mapped",
                "field": "text",
            })

    return {
        "records_audited": len(records),
        "document_related_records": sum(family_counts[f] for f in DOCUMENT_FAMILIES),
        "related_documents": related_document_count,
        "distinct_document_ids": len(document_ids),
        "binary_file_references": binary_reference_count,
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
        "binary_content_downloaded_or_verified": False,
        "legal_document_completeness_proven": False,
    }


def audit_database(db: sqlite3.Connection, source_name: str | None = None) -> dict[str, Any]:
    query = "SELECT mapped_payload_json FROM normalized_legal_record"
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"
    records = [json.loads(row[0]) for row in db.execute(query, params)]
    return audit_document_assets(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit legal document and binary-asset references")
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
        print(f"LEGAL_DOCUMENT_ASSET_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
