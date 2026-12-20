#!/usr/bin/env python3
"""Read-only integrity and receipt report for a PICO SQLite legal staging database."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def validate_database(database: Path) -> dict[str, Any]:
    if not database.is_file():
        raise FileNotFoundError(database)
    uri = database.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        integrity_rows = [row[0] for row in connection.execute("PRAGMA integrity_check")]
        foreign_key_errors = [
            dict(row) for row in connection.execute("PRAGMA foreign_key_check")
        ]
        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        required = {"source_datasets", "source_records"}
        missing_tables = sorted(required - tables)
        dataset_rows = []
        record_count = 0
        if not missing_tables:
            for row in connection.execute(
                """SELECT d.dataset_name, d.source_url, d.compressed_sha256,
                          d.compressed_bytes, d.record_count, d.duplicate_count,
                          d.missing_id_count, d.status,
                          COUNT(r.source_item_id) AS stored_rows
                   FROM source_datasets AS d
                   LEFT JOIN source_records AS r
                     ON r.dataset_name = d.dataset_name
                   GROUP BY d.dataset_name
                   ORDER BY d.dataset_name"""
            ):
                item = dict(row)
                record_count += int(item["stored_rows"])
                dataset_rows.append(item)
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "database": str(database.resolve()),
            "integrity_check": "ok" if integrity_rows == ["ok"] else integrity_rows,
            "foreign_key_errors": foreign_key_errors,
            "missing_required_tables": missing_tables,
            "dataset_count": len(dataset_rows),
            "stored_source_record_count": record_count,
            "datasets": dataset_rows,
            "valid": (
                integrity_rows == ["ok"]
                and not foreign_key_errors
                and not missing_tables
            ),
        }
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = validate_database(args.database)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    print(rendered)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    return 0 if result["valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
