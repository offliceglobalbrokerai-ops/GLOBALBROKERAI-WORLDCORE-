"""Reconcile imported legal records against an authoritative source inventory.

The inventory must be generated from an official catalogue/distribution. This module
compares stable IRIs; it does not guess missing identifiers or claim completeness when
no authoritative inventory has been supplied.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def reconcile_records(
    connection: sqlite3.Connection,
    source_name: str,
    expected_records: list[dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(source_name, str) or not source_name.strip():
        raise ValueError("source_name must be a non-empty string")

    expected_ids: list[str] = []
    malformed: list[dict[str, Any]] = []
    for index, record in enumerate(expected_records):
        if not isinstance(record, dict):
            malformed.append({"index": index, "reason": "record is not an object"})
            continue
        identifier = record.get("iri") or record.get("@id") or record.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            malformed.append({"index": index, "reason": "missing stable iri/@id/id"})
            continue
        expected_ids.append(identifier.strip())

    counts = Counter(expected_ids)
    duplicates = sorted(identifier for identifier, count in counts.items() if count > 1)
    expected_unique = set(expected_ids)
    imported_rows = connection.execute(
        """SELECT source_record_id, record_type, payload_sha256
           FROM source_record WHERE source_name=? ORDER BY source_record_id""",
        (source_name,),
    ).fetchall()
    imported = {row[0]: {"record_type": row[1], "payload_sha256": row[2]}
                for row in imported_rows}
    imported_ids = set(imported)

    missing = sorted(expected_unique - imported_ids)
    unexpected = sorted(imported_ids - expected_unique)
    matched = sorted(expected_unique & imported_ids)

    return {
        "source_name": source_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": (
            "incomplete" if malformed or duplicates or missing or unexpected
            else "matched"
        ),
        "expected_records_total": len(expected_records),
        "expected_records_unique": len(expected_unique),
        "imported_records_unique": len(imported_ids),
        "matched_records": len(matched),
        "missing_records": missing,
        "unexpected_imported_records": unexpected,
        "duplicate_expected_identifiers": duplicates,
        "malformed_expected_records": malformed,
        "coverage_ratio": (
            round(len(matched) / len(expected_unique), 6) if expected_unique else None
        ),
        "authoritative_inventory_required": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconcile legal import with source inventory")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("records"), list):
            raise ValueError("Manifest must be an object containing a records array")
        source_name = manifest.get("source_name")
        connection = sqlite3.connect(args.database)
        try:
            report = reconcile_records(connection, source_name, manifest["records"])
        finally:
            connection.close()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
            encoding="utf-8",
        )
        print(json.dumps({
            "status": report["status"],
            "matched": report["matched_records"],
            "missing": len(report["missing_records"]),
            "unexpected": len(report["unexpected_imported_records"]),
            "report": str(args.output),
        }, ensure_ascii=False))
        return 0 if report["status"] == "matched" else 1
    except (OSError, ValueError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f"RECONCILIATION_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
