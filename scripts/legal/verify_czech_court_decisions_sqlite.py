#!/usr/bin/env python3
"""Verify SQLite staging rows against local Parquet source files.

Checks per-file source hashes and row counts, partition totals, duplicate
source identities, JSON parseability and provenance completeness. It does not
claim semantic correctness of legal metadata or license clearance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


TABLES = {
    "justice": "decisions_justice",
    "czcdc": "decisions_czcdc",
    "unclassified": "decisions_unclassified",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_dir", type=Path, nargs="?", default=(
        Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/cz-court-decisions"
    ))
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--sample-json", type=int, default=100)
    args = parser.parse_args()
    root = args.dataset_dir.expanduser().resolve()
    db = (args.db or root / "judikatura-staging.sqlite3").expanduser().resolve()
    if args.sample_json < 0:
        parser.error("--sample-json cannot be negative")
    if not root.is_dir():
        print(f"ERROR: dataset directory not found: {root}", file=sys.stderr)
        return 2
    if not db.is_file():
        print(f"ERROR: SQLite database not found: {db}", file=sys.stderr)
        return 2

    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("Missing dependency. Install with: python -m pip install pyarrow", file=sys.stderr)
        return 2

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    errors: list[str] = []
    per_partition: dict[str, dict] = {}
    total_source_rows = 0
    total_imported_rows = 0

    for partition, table in TABLES.items():
        source_files = sorted(
            p for p in root.rglob("*.parquet")
            if partition in p.parts
        )
        expected_by_file: dict[str, int] = {}
        for file_path in source_files:
            relative = file_path.relative_to(root).as_posix()
            try:
                expected_by_file[relative] = pq.ParquetFile(file_path).metadata.num_rows
            except Exception as exc:
                errors.append(f"Cannot read source metadata {relative}: {type(exc).__name__}: {exc}")

        imported = conn.execute(
            f"""SELECT source_file, COUNT(*) AS rows,
                       MIN(source_sha256) AS min_sha256,
                       MAX(source_sha256) AS max_sha256,
                       COUNT(DISTINCT source_row) AS distinct_source_rows,
                       MIN(source_row) AS min_source_row,
                       MAX(source_row) AS max_source_row,
                       SUM(CASE WHEN source_sha256='' OR source_sha256 IS NULL
                                OR declared_license='' OR declared_license IS NULL
                                OR commercial_status='' OR commercial_status IS NULL
                                THEN 1 ELSE 0 END) AS missing_provenance
                FROM {table} GROUP BY source_file"""
        ).fetchall()
        imported_by_file = {row["source_file"]: row for row in imported}
        partition_source_rows = sum(expected_by_file.values())
        partition_imported_rows = sum(row["rows"] for row in imported)
        mismatches = []
        for source_file, expected in expected_by_file.items():
            actual = imported_by_file.get(source_file)
            if actual is None:
                mismatches.append({"source_file": source_file, "expected": expected, "actual": 0})
            elif actual["rows"] != expected:
                mismatches.append({
                    "source_file": source_file,
                    "expected": expected,
                    "actual": actual["rows"],
                })
            elif actual["distinct_source_rows"] != expected:
                mismatches.append({
                    "source_file": source_file,
                    "expected_distinct_source_rows": expected,
                    "actual_distinct_source_rows": actual["distinct_source_rows"],
                })
            else:
                current_hash = sha256_file(root / source_file)
                if actual["min_sha256"] != current_hash or actual["max_sha256"] != current_hash:
                    errors.append(f"{partition}: source SHA-256 mismatch for {source_file}")
        extra_files = sorted(set(imported_by_file) - set(expected_by_file))
        if extra_files:
            errors.append(f"{partition}: database contains source files absent from Parquet tree: {extra_files}")
        if mismatches:
            errors.append(f"{partition}: source/import row mismatches: {mismatches[:20]}")

        missing_provenance = sum(row["missing_provenance"] or 0 for row in imported)
        if missing_provenance:
            errors.append(f"{partition}: {missing_provenance} rows have incomplete provenance")

        sample_count = min(args.sample_json, partition_imported_rows)
        bad_json = 0
        if sample_count:
            sample_rows = conn.execute(
                f"SELECT raw_json FROM {table} ORDER BY record_id LIMIT ?",
                (sample_count,),
            ).fetchall()
            for row in sample_rows:
                try:
                    json.loads(row["raw_json"])
                except (TypeError, json.JSONDecodeError):
                    bad_json += 1
        if bad_json:
            errors.append(f"{partition}: {bad_json} sampled raw_json values are invalid")

        per_partition[partition] = {
            "source_files": len(source_files),
            "source_rows": partition_source_rows,
            "imported_files": len(imported),
            "imported_rows": partition_imported_rows,
            "row_count_matches": partition_source_rows == partition_imported_rows and not mismatches,
            "missing_provenance_rows": missing_provenance,
            "sampled_json_rows": sample_count,
            "invalid_sampled_json_rows": bad_json,
            "extra_database_files": extra_files,
        }
        total_source_rows += partition_source_rows
        total_imported_rows += partition_imported_rows

    conn.close()
    report = {
        "database": str(db),
        "source_root": str(root),
        "partitions": per_partition,
        "total_source_rows": total_source_rows,
        "total_imported_rows": total_imported_rows,
        "errors": errors,
        "result": "PASS" if not errors and total_source_rows == total_imported_rows else "FAIL",
        "scope_note": (
            "This verifies file-level row-count and staging provenance consistency. "
            "It does not verify legal meaning, source authenticity, completeness of all "
            "Czech case law, or commercial reuse rights."
        ),
    }
    output = root / "sqlite-verification-report.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
