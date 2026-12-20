"""Streaming JSON-LD importer for large e-Sbírka distributions.

Unlike legal_ingest.py, this module never loads a complete distribution into memory.
It streams a top-level JSON array (the e-Sbírka "položky" / JSON-LD "@graph" array)
from plain JSON or gzip files and commits records in bounded batches.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, TextIO

from worldcore.legal_ingest import SCHEMA, record_identifier, record_type, sha256


ARRAY_START = re.compile(r'"(?:položky|@graph|items|graph)"\s*:\s*\[')


def _find_array_start(stream: TextIO, chunk_size: int = 65536) -> tuple[str, str]:
    buffer = ""
    while True:
        chunk = stream.read(chunk_size)
        if not chunk and not buffer:
            raise ValueError("Empty JSON input")
        buffer += chunk
        match = ARRAY_START.search(buffer)
        if match:
            return buffer[match.end():], "array"
        if not chunk:
            raise ValueError("No supported JSON-LD array (položky/@graph) found")
        # Keep enough overlap for a key split across chunk boundaries.
        if len(buffer) > chunk_size * 2:
            buffer = buffer[-chunk_size:]


def iter_jsonld_records(stream: TextIO, chunk_size: int = 65536) -> Iterator[dict[str, Any]]:
    """Yield object records and reject malformed separators or trailing data.

    The supported export shape is a JSON object whose final property is one of
    the supported graph arrays. Rejecting unparsed suffixes prevents a valid-looking
    prefix from being accepted as a complete legal dataset.
    """
    if chunk_size < 1:
        raise ValueError('chunk_size must be at least 1')
    buffer, _ = _find_array_start(stream, chunk_size)
    decoder = json.JSONDecoder()
    first = True
    while True:
        buffer = buffer.lstrip()
        while not buffer:
            chunk = stream.read(chunk_size)
            if not chunk:
                raise ValueError('Unexpected end of file inside JSON-LD array')
            buffer += chunk
            buffer = buffer.lstrip()
        if first:
            if buffer.startswith(']'):
                buffer = buffer[1:]
                break
        else:
            if buffer.startswith(','):
                buffer = buffer[1:].lstrip()
                while not buffer:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        raise ValueError('Trailing comma or truncated JSON-LD array')
                    buffer += chunk
                    buffer = buffer.lstrip()
                if buffer.startswith(']'):
                    raise ValueError('Trailing comma in JSON-LD array')
            elif buffer.startswith(']'):
                buffer = buffer[1:]
                break
            else:
                raise ValueError('Expected comma or closing bracket between JSON-LD records')
        while True:
            try:
                value, end = decoder.raw_decode(buffer)
                break
            except json.JSONDecodeError:
                chunk = stream.read(chunk_size)
                if not chunk:
                    raise ValueError('Invalid or truncated JSON-LD record')
                buffer += chunk
        if not isinstance(value, dict):
            raise ValueError('JSON-LD graph contains a non-object record')
        yield value
        buffer = buffer[end:]
        first = False
    # Current official export shape closes the containing JSON object after the
    # graph array. Do not silently ignore garbage, another object, or truncation.
    tail = buffer + stream.read()
    if not re.fullmatch(r'\s*}\s*', tail):
        raise ValueError('Unexpected or invalid data after JSON-LD graph array')

def _open_text(path: Path) -> TextIO:
    if path.suffix.lower() == ".gz":
        return gzip.open(path, "rt", encoding="utf-8-sig")
    return path.open("r", encoding="utf-8-sig")


def ingest_stream(
    connection: sqlite3.Connection, path: Path, source_name: str,
    source_uri: str | None = None, batch_size: int = 500,
) -> dict[str, int | str]:
    if batch_size < 1:
        raise ValueError('batch_size must be at least 1')
    file_hash = hashlib.sha256()
    with path.open('rb') as binary:
        for chunk in iter(lambda: binary.read(1024 * 1024), b''):
            file_hash.update(chunk)
    digest = file_hash.hexdigest()
    retrieved_at = datetime.now(timezone.utc).isoformat()
    # Bounded batches are written under one savepoint. A truncated file or
    # malformed record rolls back every row and the snapshot marker.
    connection.execute('SAVEPOINT legal_stream_import')
    try:
        connection.execute('''INSERT OR IGNORE INTO source_snapshot
            (source_name, source_uri, local_path, retrieved_at, sha256, byte_length)
            VALUES (?, ?, ?, ?, ?, ?)''',
            (source_name, source_uri, str(path), retrieved_at, digest, path.stat().st_size))
        inserted = updated = unchanged = seen = 0
        batch: list[tuple[Any, ...]] = []
        # A temporary primary-key table detects duplicate identifiers in this
        # snapshot without retaining every identifier in Python memory.
        connection.execute('CREATE TEMP TABLE IF NOT EXISTS legal_stream_seen_id (record_id TEXT PRIMARY KEY)')
        connection.execute('DELETE FROM legal_stream_seen_id')

        def flush() -> None:
            nonlocal inserted, updated, unchanged
            for identifier, kind, payload_json, payload_hash in batch:
                old = connection.execute(
                    'SELECT payload_sha256 FROM source_record WHERE source_name=? AND source_record_id=?',
                    (source_name, identifier),
                ).fetchone()
                if old is None:
                    connection.execute('''INSERT INTO source_record
                        (source_name, source_record_id, record_type, payload_json, payload_sha256, first_seen_at, last_seen_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)''',
                        (source_name, identifier, kind, payload_json, payload_hash, retrieved_at, retrieved_at))
                    inserted += 1
                elif old[0] != payload_hash:
                    connection.execute('''UPDATE source_record SET record_type=?, payload_json=?, payload_sha256=?, last_seen_at=?
                        WHERE source_name=? AND source_record_id=?''',
                        (kind, payload_json, payload_hash, retrieved_at, source_name, identifier))
                    updated += 1
                else:
                    unchanged += 1
            batch.clear()

        with _open_text(path) as stream:
            for item in iter_jsonld_records(stream):
                identifier = record_identifier(item)
                try:
                    connection.execute('INSERT INTO legal_stream_seen_id(record_id) VALUES (?)', (identifier,))
                except sqlite3.IntegrityError as exc:
                    raise ValueError(f'Duplicate record identifier in input snapshot: {identifier}') from exc
                payload_json = json.dumps(item, ensure_ascii=False, sort_keys=True)
                batch.append((identifier, record_type(item), payload_json, sha256(payload_json.encode('utf-8'))))
                seen += 1
                if len(batch) >= batch_size:
                    flush()
        if batch:
            flush()
        connection.execute('DELETE FROM legal_stream_seen_id')
        connection.execute('RELEASE SAVEPOINT legal_stream_import')
        connection.commit()
    except BaseException:
        connection.execute('ROLLBACK TO SAVEPOINT legal_stream_import')
        connection.execute('RELEASE SAVEPOINT legal_stream_import')
        connection.rollback()
        raise
    return {'source_name': source_name, 'snapshot_sha256': digest, 'records_seen': seen,
            'records_inserted': inserted, 'records_updated': updated, 'records_unchanged': unchanged}

def main() -> int:
    parser = argparse.ArgumentParser(description="Stream large e-Sbírka JSON-LD files into SQLite")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--source-name", required=True)
    parser.add_argument("--source-uri")
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    connection = sqlite3.connect(args.database)
    connection.executescript(SCHEMA)
    try:
        for path in args.files:
            if not path.is_file():
                raise FileNotFoundError(path)
            result = ingest_stream(
                connection, path, args.source_name, args.source_uri, args.batch_size
            )
            print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f"IMPORT_ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
