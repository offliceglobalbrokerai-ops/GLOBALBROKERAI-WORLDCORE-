#!/usr/bin/env python3
"""Import Czech court-decision Parquet files into a provenance-preserving SQLite DB.

This is a loss-minimizing staging import, not a semantic legal-data normalizer:
original columns are retained as JSON and are never renamed or inferred.
The two upstream partitions are stored in separate tables.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LICENSE_INFO = {
    "justice": {
        "declared_license": "CC-BY-4.0",
        "commercial_status": "review_required_metadata_conflict",
    },
    "czcdc": {
        "declared_license": "CC-BY-NC-SA-4.0",
        "commercial_status": "non_commercial_only_pending_source_review",
    },
    "unclassified": {
        "declared_license": "unknown",
        "commercial_status": "blocked_unknown_license",
    },
}


def json_value(value: Any) -> Any:
    if hasattr(value, "as_py"):
        return json_value(value.as_py())
    if isinstance(value, dict):
        return {str(k): json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_value(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def partition_for(path: Path) -> str:
    if "justice" in path.parts:
        return "justice"
    if "czcdc" in path.parts:
        return "czcdc"
    return "unclassified"


def table_for(partition: str) -> str:
    return {
        "justice": "decisions_justice",
        "czcdc": "decisions_czcdc",
        "unclassified": "decisions_unclassified",
    }[partition]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_dir", type=Path, nargs="?", default=(
        Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/cz-court-decisions"
    ))
    parser.add_argument("--db", type=Path, default=None,
                        help="SQLite output path (default: <dataset_dir>/judikatura-staging.sqlite3)")
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    root = args.dataset_dir.expanduser().resolve()
    db_path = (args.db or (root / "judikatura-staging.sqlite3")).expanduser().resolve()

    if args.batch_size < 1:
        parser.error("--batch-size must be at least 1")
    if not root.is_dir():
        print(f"ERROR: dataset directory not found: {root}", file=sys.stderr)
        return 2
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("Missing dependency. Install with: python -m pip install pyarrow", file=sys.stderr)
        return 2

    files = sorted(p for p in root.rglob("*.parquet") if p.resolve() != db_path)
    if not files:
        print(f"ERROR: no Parquet files found below {root}", file=sys.stderr)
        return 2

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS import_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS import_files (
            source_file TEXT PRIMARY KEY,
            partition_name TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            imported_rows INTEGER NOT NULL,
            imported_at_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS decisions_justice (
            record_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            source_row INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL,
            declared_license TEXT NOT NULL,
            commercial_status TEXT NOT NULL,
            raw_json TEXT NOT NULL,
            UNIQUE(source_file, source_row)
        );
        CREATE TABLE IF NOT EXISTS decisions_czcdc (
            record_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            source_row INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL,
            declared_license TEXT NOT NULL,
            commercial_status TEXT NOT NULL,
            raw_json TEXT NOT NULL,
            UNIQUE(source_file, source_row)
        );
        CREATE TABLE IF NOT EXISTS decisions_unclassified (
            record_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            source_row INTEGER NOT NULL,
            source_sha256 TEXT NOT NULL,
            declared_license TEXT NOT NULL,
            commercial_status TEXT NOT NULL,
            raw_json TEXT NOT NULL,
            UNIQUE(source_file, source_row)
        );
    """)

    now = datetime.now(timezone.utc).isoformat()
    conn.execute("INSERT OR REPLACE INTO import_metadata(key,value) VALUES(?,?)",
                 ("dataset", "overthelex/cz-court-decisions"))
    conn.execute("INSERT OR REPLACE INTO import_metadata(key,value) VALUES(?,?)",
                 ("source_root", str(root)))
    conn.execute("INSERT OR REPLACE INTO import_metadata(key,value) VALUES(?,?)",
                 ("imported_at_utc", now))
    conn.execute("INSERT OR REPLACE INTO import_metadata(key,value) VALUES(?,?)",
                 ("mapping_policy", "raw source columns preserved; no semantic inference"))
    conn.commit()

    totals = {"justice": 0, "czcdc": 0, "unclassified": 0}
    errors: list[str] = []
    for file_path in files:
        relative = file_path.relative_to(root).as_posix()
        partition = partition_for(file_path)
        target = table_for(partition)
        license_data = LICENSE_INFO[partition]
        try:
            file_hash = sha256_file(file_path)
            parquet = pq.ParquetFile(file_path)
            existing = conn.execute(
                "SELECT source_sha256, imported_rows FROM import_files WHERE source_file=?",
                (relative,),
            ).fetchone()
            if existing and existing[0] == file_hash:
                totals[partition] += existing[1]
                continue
            # Clear prior or interrupted rows before rebuilding this source file.
            # This also makes reruns safe after an interrupted first import.
            with conn:
                conn.execute(f"DELETE FROM {target} WHERE source_file=?", (relative,))
                conn.execute("DELETE FROM import_files WHERE source_file=?", (relative,))

            row_offset = 0
            for batch in parquet.iter_batches(batch_size=args.batch_size):
                rows = batch.to_pylist()
                prepared = []
                for index, row in enumerate(rows):
                    source_row = row_offset + index
                    raw = json.dumps(json_value(row), ensure_ascii=False,
                                     sort_keys=True, separators=(",", ":"))
                    record_id = hashlib.sha256(
                        f"{partition}:{relative}:{source_row}:{file_hash}".encode("utf-8")
                    ).hexdigest()
                    prepared.append((
                        record_id, relative, source_row, file_hash,
                        license_data["declared_license"], license_data["commercial_status"], raw,
                    ))
                with conn:
                    conn.executemany(
                        f"""INSERT OR REPLACE INTO {target}
                        (record_id,source_file,source_row,source_sha256,declared_license,
                         commercial_status,raw_json) VALUES(?,?,?,?,?,?,?)""",
                        prepared,
                    )
                row_offset += len(rows)

            with conn:
                conn.execute(
                    """INSERT OR REPLACE INTO import_files
                    (source_file,partition_name,source_sha256,imported_rows,imported_at_utc)
                    VALUES(?,?,?,?,?)""",
                    (relative, partition, file_hash, row_offset, now),
                )
            totals[partition] += row_offset
            print(f"IMPORTED {partition}: {relative} ({row_offset} rows)")
        except Exception as exc:
            errors.append(f"{relative}: {type(exc).__name__}: {exc}")
            print(f"ERROR {relative}: {type(exc).__name__}: {exc}", file=sys.stderr)

    summary = {
        "database": str(db_path),
        "imported_rows_this_run": totals,
        "errors": errors,
        "license_warning": (
            "The dataset's top-level metadata and partition-level license declarations "
            "conflict. Commercial use remains blocked pending source-level legal review."
        ),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    conn.close()
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
