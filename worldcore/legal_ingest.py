"""Offline-first importer for e-Sbírka OpenData JSON-LD snapshots.

This module deliberately does not call the public API. Downloaded source files are
provided locally, preserving source snapshots and their hashes. A separate authenticated
connector can be added after API registration and schema compatibility verification.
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
from typing import Any, Iterable


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS source_snapshot (
    id INTEGER PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_uri TEXT,
    local_path TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    byte_length INTEGER NOT NULL,
    UNIQUE(source_name, sha256)
);
CREATE TABLE IF NOT EXISTS source_record (
    id INTEGER PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    record_type TEXT,
    payload_json TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE(source_name, source_record_id)
);
CREATE INDEX IF NOT EXISTS idx_source_record_type ON source_record(record_type);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_payload(path: Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix.lower() == ".gz":
        return gzip.decompress(raw)
    return raw


def records_from_jsonld(value: Any) -> list[dict[str, Any]]:
    """Extract graph-like JSON-LD records without rewriting their source fields."""
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        raise ValueError("JSON-LD root must be an object or array")

    for key in ("položky", "@graph", "items", "graph"):
        candidate = value.get(key)
        if isinstance(candidate, list):
            return [item for item in candidate if isinstance(item, dict)]

    # Some JSON-LD exports contain one record per file.
    if "@id" in value or "iri" in value:
        return [value]
    raise ValueError("No supported JSON-LD record collection found")


def record_identifier(record: dict[str, Any]) -> str:
    identifier = record.get("iri") or record.get("@id")
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Record is missing a stable iri/@id")
    return identifier.strip()


def record_type(record: dict[str, Any]) -> str | None:
    value = record.get("typ", record.get("@type"))
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "|".join(str(item) for item in value)
    return None


def connect(database: Path) -> sqlite3.Connection:
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.executescript(SCHEMA)
    return connection


def ingest_file(
    connection: sqlite3.Connection,
    path: Path,
    source_name: str,
    source_uri: str | None = None,
) -> dict[str, int | str]:
    payload = read_payload(path)
    digest = sha256(payload)
    retrieved_at = utc_now()
    decoded = json.loads(payload.decode("utf-8-sig"))
    records = records_from_jsonld(decoded)

    connection.execute(
        """INSERT OR IGNORE INTO source_snapshot
        (source_name, source_uri, local_path, retrieved_at, sha256, byte_length)
        VALUES (?, ?, ?, ?, ?, ?)""",
        (source_name, source_uri, str(path), retrieved_at, digest, len(payload)),
    )

    inserted = 0
    updated = 0
    for record in records:
        identifier = record_identifier(record)
        record_json = json.dumps(record, ensure_ascii=False, sort_keys=True)
        record_hash = sha256(record_json.encode("utf-8"))
        cursor = connection.execute(
            """SELECT payload_sha256 FROM source_record
            WHERE source_name = ? AND source_record_id = ?""",
            (source_name, identifier),
        )
        existing = cursor.fetchone()
        if existing is None:
            connection.execute(
                """INSERT INTO source_record
                (source_name, source_record_id, record_type, payload_json,
                 payload_sha256, first_seen_at, last_seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (source_name, identifier, record_type(record), record_json,
                 record_hash, retrieved_at, retrieved_at),
            )
            inserted += 1
        elif existing[0] != record_hash:
            connection.execute(
                """UPDATE source_record SET record_type = ?, payload_json = ?,
                payload_sha256 = ?, last_seen_at = ?
                WHERE source_name = ? AND source_record_id = ?""",
                (record_type(record), record_json, record_hash, retrieved_at,
                 source_name, identifier),
            )
            updated += 1

    connection.commit()
    return {
        "source_name": source_name,
        "snapshot_sha256": digest,
        "records_seen": len(records),
        "records_inserted": inserted,
        "records_updated": updated,
        "records_unchanged": len(records) - inserted - updated,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Import local e-Sbírka JSON-LD snapshots")
    parser.add_argument("--database", type=Path, required=True, help="SQLite database path")
    parser.add_argument("--source-name", required=True, help="Dataset name, e.g. legal-act-fragment")
    parser.add_argument("--source-uri", help="Official dataset or distribution URL")
    parser.add_argument("files", nargs="+", type=Path, help="JSON-LD or .jsonld.gz files")
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    connection = connect(args.database)
    try:
        for path in args.files:
            if not path.is_file():
                raise FileNotFoundError(path)
            result = ingest_file(connection, path, args.source_name, args.source_uri)
            print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, json.JSONDecodeError, sqlite3.Error) as exc:
        print(f"IMPORT_ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
