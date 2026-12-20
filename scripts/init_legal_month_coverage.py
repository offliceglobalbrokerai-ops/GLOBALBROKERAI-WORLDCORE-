#!/usr/bin/env python3
"""Generate an explicit 12-month coverage ledger for a legal source collection."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def build_rows(
    source_family_id: str,
    collection_id: str,
    jurisdiction: str,
    start_year: int,
    end_year: int,
) -> list[dict[str, Any]]:
    if start_year > end_year:
        raise ValueError("start_year must be less than or equal to end_year")
    rows = []
    for year in range(start_year, end_year + 1):
        for month in range(1, 13):
            rows.append(
                {
                    "schema_version": "1.0.0",
                    "source_family_id": source_family_id,
                    "collection_id": collection_id,
                    "jurisdiction": jurisdiction,
                    "year": year,
                    "month": month,
                    "status": "not_checked",
                    "checked_at": None,
                    "source_evidence": {
                        "uri": None,
                        "snapshot_sha256": None,
                        "source_count": None,
                        "source_last_modified": None,
                        "response_or_file_sha256": None,
                    },
                    "counts": {
                        "discovered_records": 0,
                        "downloaded_files": 0,
                        "imported_records": 0,
                        "unique_records": 0,
                        "duplicates": 0,
                        "rejected": 0,
                        "unresolved_links": 0,
                    },
                    "rights_review": {
                        "status": "not_reviewed",
                        "terms_uri": None,
                        "notes": "",
                    },
                    "import_receipt": None,
                    "notes": [
                        "Scaffold only: month has not been checked against the authoritative source."
                    ],
                }
            )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-family", required=True)
    parser.add_argument("--collection", required=True)
    parser.add_argument("--jurisdiction", default="CZ")
    parser.add_argument("--start-year", required=True, type=int)
    parser.add_argument("--end-year", required=True, type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    rows = build_rows(
        args.source_family,
        args.collection,
        args.jurisdiction,
        args.start_year,
        args.end_year,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    print(
        f"Created {len(rows)} unchecked month rows for "
        f"{args.collection} ({args.start_year}-{args.end_year}) at {args.output}"
    )
    print("No month is marked downloaded, empty, verified, or complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
