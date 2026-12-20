#!/usr/bin/env python3
"""Stream e-Sbírka JSON-LD gzip datasets into a local SQLite staging archive.

Install optional streaming dependency with: python -m pip install ijson
Raw source files remain immutable and outside Git. This importer does not claim
that a partial dataset constitutes a complete legal corpus.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PARSER_VERSION = "1.0.0"
BATCH_SIZE = 500


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_source_id(item: Any) -> str | None:
    if not isinstance(item, dict):
        return None
    for key in ("@id", "iri", "akt-iri", "id", "uri"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            nested = value.get("@id") or value.get("iri")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
    return None


def init_db(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS source_datasets (
            dataset_name TEXT PRIMARY KEY,
            source_url TEXT NOT NULL,
            local_path TEXT NOT NULL,
            compressed_sha256 TEXT NOT NULL,
            compressed_bytes INTEGER NOT NULL,
            imported_at TEXT NOT NULL,
            parser_version TEXT NOT NULL,
            record_count INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL,
            missing_id_count INTEGER NOT NULL,
            status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS source_records (
            dataset_name TEXT NOT NULL,
            source_item_id TEXT NOT NULL,
            entity_type TEXT,
            payload_json TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            PRIMARY KEY (dataset_name, source_item_id),
            FOREIGN KEY (dataset_name) REFERENCES source_datasets(dataset_name)
                DEFERRABLE INITIALLY DEFERRED
        );
        CREATE INDEX IF NOT EXISTS idx_source_records_id
            ON source_records(source_item_id);
        """
    )


def detect_items_prefix(path: Path) -> str:
    try:
        import ijson
    except ImportError as exc:
        raise RuntimeError(
            "Missing streaming dependency 'ijson'. Install it with: "
            "python -m pip install ijson"
        ) from exc

    with gzip.open(path, "rb") as stream:
        for prefix, event, _value in ijson.parse(stream):
            if event == "start_array" and prefix in ("@graph", "položky", "items", "results"):
                return prefix + ".item"
            if event == "start_array" and prefix == "":
                return "item"
    raise ValueError(
        f"No supported top-level JSON array found in {path.name}; "
        "expected @graph, položky, items, results, or a root array."
    )


def iter_items(path: Path, prefix: str) -> Iterator[Any]:
    import ijson

    with gzip.open(path, "rb") as stream:
        yield from ijson.items(stream, prefix)


def import_dataset(
    connection: sqlite3.Connection,
    path: Path,
    source_url: str,
    batch_size: int = BATCH_SIZE,
) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(path)
    prefix = detect_items_prefix(path)
    digest = sha256_file(path)
    size = path.stat().st_size
    imported_at = utc_now()
    dataset_name = path.name
    seen = 0
    duplicates = 0
    missing_ids = 0
    batch: list[tuple[str, str, str, str, str, str]] = []

    # Deferred foreign key allows the dataset receipt to be written at commit.
    connection.execute("BEGIN")
    try:
        for item in iter_items(path, prefix):
            seen += 1
            source_id = extract_source_id(item)
            if source_id is None:
                missing_ids += 1
                source_id = f"__missing_id__:{seen}"
            payload = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            entity_type = None
            if isinstance(item, dict):
                raw_type = item.get("@type") or item.get("typ")
                if isinstance(raw_type, str):
                    entity_type = raw_type
                elif isinstance(raw_type, list):
                    entity_type = "|".join(str(value) for value in raw_type)
            batch.append((dataset_name, source_id, entity_type, payload, payload_hash, imported_at))
            if len(batch) >= batch_size:
                before = connection.total_changes
                connection.executemany(
                    """INSERT OR IGNORE INTO source_records
                    (dataset_name, source_item_id, entity_type, payload_json,
                     payload_sha256, imported_at) VALUES (?, ?, ?, ?, ?, ?)""",
                    batch,
                )
                duplicates += len(batch) - (connection.total_changes - before)
                batch.clear()

        if batch:
            before = connection.total_changes
            connection.executemany(
                """INSERT OR IGNORE INTO source_records
                (dataset_name, source_item_id, entity_type, payload_json,
                 payload_sha256, imported_at) VALUES (?, ?, ?, ?, ?, ?)""",
                batch,
            )
            duplicates += len(batch) - (connection.total_changes - before)

        connection.execute(
            """INSERT INTO source_datasets
            (dataset_name, source_url, local_path, compressed_sha256,
             compressed_bytes, imported_at, parser_version, record_count,
             duplicate_count, missing_id_count, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'imported')
            ON CONFLICT(dataset_name) DO UPDATE SET
                source_url=excluded.source_url,
                local_path=excluded.local_path,
                compressed_sha256=excluded.compressed_sha256,
                compressed_bytes=excluded.compressed_bytes,
                imported_at=excluded.imported_at,
                parser_version=excluded.parser_version,
                record_count=excluded.record_count,
                duplicate_count=excluded.duplicate_count,
                missing_id_count=excluded.missing_id_count,
                status=excluded.status""",
            (dataset_name, source_url, str(path.resolve()), digest, size,
             imported_at, PARSER_VERSION, seen, duplicates, missing_ids),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise

    return {
        "dataset_name": dataset_name,
        "source_url": source_url,
        "compressed_sha256": digest,
        "compressed_bytes": size,
        "records_seen": seen,
        "records_inserted": seen - duplicates,
        "duplicates": duplicates,
        "missing_source_ids": missing_ids,
        "parser_version": PARSER_VERSION,
        "imported_at": imported_at,
        "status": "imported_with_missing_ids" if missing_ids else "imported",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("pico_legal_data/esbirka"))
    parser.add_argument("--database", type=Path, default=Path("pico_legal_data/pico_legal_staging.sqlite3"))
    parser.add_argument("--inventory", type=Path, default=Path("data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json"))
    parser.add_argument("--only", nargs="*", help="Exact .jsonld.gz dataset filenames")
    args = parser.parse_args()

    if not args.inventory.is_file():
        parser.error(f"Inventory not found: {args.inventory}")
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    by_name = {item["name"]: item for item in inventory.get("files", [])}
    names = args.only or sorted(path.name for path in args.input_dir.glob("*.jsonld.gz"))
    unknown = sorted(set(names) - set(by_name))
    if unknown:
        parser.error("Datasets absent from source inventory: " + ", ".join(unknown))
    if not names:
        parser.error(f"No .jsonld.gz files found in {args.input_dir}")

    args.database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(args.database)
    init_db(connection)
    receipts = []
    failures = []
    try:
        for name in names:
            item = by_name[name]
            path = args.input_dir / name
            try:
                receipt = import_dataset(connection, path, item["url"])
                receipts.append(receipt)
                print(
                    f"{receipt['status']}: {name} "
                    f"seen={receipt['records_seen']} inserted={receipt['records_inserted']} "
                    f"duplicates={receipt['duplicates']}",
                    flush=True,
                )
            except Exception as exc:
                failures.append({"dataset_name": name, "error": f"{type(exc).__name__}: {exc}"})
                print(f"FAILED: {name}: {exc}", file=sys.stderr, flush=True)
    finally:
        connection.close()

    report = {
        "generated_at": utc_now(),
        "database": str(args.database.resolve()),
        "parser_version": PARSER_VERSION,
        "datasets_attempted": len(names),
        "datasets_imported": len(receipts),
        "datasets_failed": len(failures),
        "records_seen": sum(row["records_seen"] for row in receipts),
        "records_inserted": sum(row["records_inserted"] for row in receipts),
        "duplicates": sum(row["duplicates"] for row in receipts),
        "receipts": receipts,
        "failures": failures,
    }
    report_path = args.database.with_suffix(".import-report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Report: {report_path}")
    print(
        f"Imported datasets: {report['datasets_imported']}/{report['datasets_attempted']}; "
        f"records inserted: {report['records_inserted']}"
    )
    return 0 if not failures else 2


if __name__ == "__main__":
    raise SystemExit(main())
