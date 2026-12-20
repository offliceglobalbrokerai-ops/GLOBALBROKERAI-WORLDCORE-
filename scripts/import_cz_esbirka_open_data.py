#!/usr/bin/env python3
"""Stream official Czech e-Sbírka JSON-LD OpenData into a local SQLite corpus.

This imports source records; it never manufactures records and never writes bulk
legal text into Git. Install the optional streaming parser with:
    python -m pip install ijson

Inputs are downloaded OpenData distribution files supplied by the operator.
Each input file must be a JSON-LD object containing a top-level array named
"položky" or "@graph". Raw source records and SHA-256 hashes are retained.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

SOURCE = "https://opendata.eselpoint.cz/"
SCHEMA_VERSION = "1.0.0"
DEFAULT_TARGET = 500_000


class ImportErrorSafe(RuntimeError):
    """Raised when source data cannot be imported without losing provenance."""


def _stream_items(path: Path) -> Iterator[dict[str, Any]]:
    try:
        import ijson  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportErrorSafe(
            "Chybí ijson. Nainstalujte jej: python -m pip install ijson"
        ) from exc

    # e-Sbírka OpenData JSON-LD exports use the Czech 'položky' array.
    # A few JSON-LD distributions expose the standard @graph array instead.
    with path.open("rb") as stream:
        prefix = None
        try:
            prefix = next(
                key for key in ("položky.item", "@graph.item")
                if _has_prefix(path, key)
            )
        except StopIteration as exc:
            raise ImportErrorSafe(
                f"{path}: nenalezena očekávaná položka JSON-LD (položky/@graph)"
            ) from exc
        for item in ijson.items(stream, prefix):
            if not isinstance(item, dict):
                raise ImportErrorSafe(f"{path}: záznam není JSON objekt")
            yield item


def _has_prefix(path: Path, prefix: str) -> bool:
    import ijson  # type: ignore[import-not-found]
    with path.open("rb") as stream:
        # Parse only enough structure to confirm the array prefix exists.
        try:
            next(ijson.items(stream, prefix))
            return True
        except StopIteration:
            # Empty arrays are valid distributions; detect their key separately.
            stream.seek(0)
            for event, value in ijson.parse(stream):
                if event == "start_array" and value == prefix.rsplit(".", 1)[0]:
                    return True
            return False


def _record_identity(item: dict[str, Any]) -> str:
    identifier = item.get("@id") or item.get("iri") or item.get("iri")
    if not isinstance(identifier, str) or not identifier.strip():
        raise ImportErrorSafe("záznam nemá stabilní @id/iri; nelze bezpečně deduplikovat")
    return identifier.strip()


def _canonical(item: dict[str, Any]) -> bytes:
    try:
        return json.dumps(
            item, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ImportErrorSafe("záznam nelze kanonizovat jako JSON") from exc


def _init(db: sqlite3.Connection) -> None:
    db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=NORMAL;
        CREATE TABLE IF NOT EXISTS legal_open_data_records (
            source_id TEXT PRIMARY KEY,
            record_type TEXT NOT NULL,
            source_file TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            payload_sha256 TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            schema_version TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_legal_open_data_type
            ON legal_open_data_records(record_type);
        CREATE TABLE IF NOT EXISTS legal_open_data_import_runs (
            run_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            source_file_sha256 TEXT NOT NULL,
            imported_count INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL,
            completed INTEGER NOT NULL,
            imported_at TEXT NOT NULL
        );
    """)


def import_files(
    files: Iterable[Path],
    database: Path,
    *,
    target: int = DEFAULT_TARGET,
    chunk_size: int = 1_000,
) -> dict[str, Any]:
    if target < 1 or target > 10_000_000:
        raise ValueError("target must be between 1 and 10,000,000")
    if chunk_size < 1 or chunk_size > 10_000:
        raise ValueError("chunk_size must be between 1 and 10,000")
    database.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(database)
    _init(db)
    total = duplicates = 0
    now = datetime.now(timezone.utc).isoformat()
    try:
        for path in files:
            if total >= target:
                break
            if not path.is_file():
                raise ImportErrorSafe(f"vstupní soubor neexistuje: {path}")
            file_digest = hashlib.sha256()\n            with path.open("rb") as source_stream:\n                for block in iter(lambda: source_stream.read(1024 * 1024), b""):\n                    file_digest.update(block)\n            file_hash = file_digest.hexdigest()
            file_imported = file_duplicates = 0
            batch: list[tuple[str, str, str, str, str, str, str, str]] = []
            for item in _stream_items(path):
                if total + file_imported >= target:
                    break
                source_id = _record_identity(item)
                raw = _canonical(item)
                payload_hash = hashlib.sha256(raw).hexdigest()
                record_type = str(item.get("@type") or item.get("typ") or "unknown")
                batch.append((
                    source_id, record_type, path.name, file_hash,
                    raw.decode("utf-8"), payload_hash, now, SCHEMA_VERSION,
                ))
                if len(batch) >= chunk_size:
                    inserted = _insert_batch(db, batch)
                    file_imported += inserted
                    file_duplicates += len(batch) - inserted
                    batch.clear()
            if batch:
                inserted = _insert_batch(db, batch)
                file_imported += inserted
                file_duplicates += len(batch) - inserted
            run_id = hashlib.sha256(
                f"{path.resolve()}:{file_hash}:{now}".encode()
            ).hexdigest()
            db.execute(
                """INSERT OR REPLACE INTO legal_open_data_import_runs
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (run_id, str(path), file_hash, file_imported, file_duplicates, now),
            )
            db.commit()
            total += file_imported
            duplicates += file_duplicates
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return {
        "status": "completed_to_target_or_input_exhausted",
        "target_unique_records": target,
        "imported_unique_records": total,
        "duplicate_records_skipped": duplicates,
        "database": str(database),
        "source": SOURCE,
        "synthetic_records_created": 0,
        "legal_completeness_certified": False,
        "rights_to_redistribute_certified": False,
    }


def _insert_batch(
    db: sqlite3.Connection,
    rows: list[tuple[str, str, str, str, str, str, str, str]],
) -> int:
    before = db.total_changes
    db.executemany(
        """INSERT OR IGNORE INTO legal_open_data_records
           (source_id, record_type, source_file, source_sha256, payload_json,
            payload_sha256, imported_at, schema_version)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    return db.total_changes - before


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("data/legal/cz_esbirka.sqlite3"))
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET)
    parser.add_argument("--chunk-size", type=int, default=1_000)
    parser.add_argument("files", nargs="+", type=Path, help="stažené JSON-LD OpenData soubory")
    args = parser.parse_args()
    try:
        result = import_files(
            args.files, args.database, target=args.target, chunk_size=args.chunk_size
        )
    except (ImportErrorSafe, OSError, sqlite3.Error, ValueError) as exc:
        print(f"IMPORT FAILED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
