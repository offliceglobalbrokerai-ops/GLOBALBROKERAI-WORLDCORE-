"""Build the canonical legal graph staging layer from imported source records.

This step is deliberately separate from legal effect interpretation. It maps source
records, stores their original provenance and keeps unresolved record families visible.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from worldcore.legal_esbirka_mapper import map_esbirka_record


GRAPH_SCHEMA = """
CREATE TABLE IF NOT EXISTS normalized_legal_record (
    source_name TEXT NOT NULL,
    source_record_id TEXT NOT NULL,
    record_family TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_payload_sha256 TEXT NOT NULL,
    mapped_payload_json TEXT NOT NULL,
    unmapped_fields_json TEXT NOT NULL,
    mapping_version TEXT NOT NULL,
    PRIMARY KEY (source_name, source_record_id)
);
CREATE INDEX IF NOT EXISTS idx_normalized_legal_family
    ON normalized_legal_record(record_family);
"""


def ingest_source_records(
    connection: sqlite3.Connection,
    source_name: str | None = None,
) -> dict[str, Any]:
    connection.executescript(GRAPH_SCHEMA)
    query = """SELECT source_name, source_record_id, record_type,
                      payload_json, payload_sha256
               FROM source_record"""
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"

    seen = inserted = updated = unchanged = unmapped = 0
    families: dict[str, int] = {}
    for row in connection.execute(query, params):
        seen += 1
        src_name, source_id, stored_type, payload_json, payload_hash = row
        record = json.loads(payload_json)
        mapped = map_esbirka_record(record)
        family = mapped["record_family"]
        families[family] = families.get(family, 0) + 1
        if family == "unmapped":
            unmapped += 1

        serialized = json.dumps(mapped, ensure_ascii=False, sort_keys=True)
        unknown = json.dumps(mapped["unmapped_fields"], ensure_ascii=False)
        old = connection.execute(
            """SELECT source_payload_sha256, mapped_payload_json
               FROM normalized_legal_record
               WHERE source_name=? AND source_record_id=?""",
            (src_name, source_id),
        ).fetchone()
        values = (
            src_name, source_id, family, stored_type or mapped["source_type"],
            payload_hash, serialized, unknown, "esbirka-mapper-v2",
        )
        if old is None:
            connection.execute(
                """INSERT INTO normalized_legal_record
                (source_name, source_record_id, record_family, source_type,
                 source_payload_sha256, mapped_payload_json, unmapped_fields_json,
                 mapping_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
            inserted += 1
        elif old[0] != payload_hash or old[1] != serialized:
            connection.execute(
                """UPDATE normalized_legal_record
                   SET record_family=?, source_type=?, source_payload_sha256=?,
                       mapped_payload_json=?, unmapped_fields_json=?, mapping_version=?
                   WHERE source_name=? AND source_record_id=?""",
                (family, stored_type or mapped["source_type"], payload_hash,
                 serialized, unknown, "esbirka-mapper-v2", src_name, source_id),
            )
            updated += 1
        else:
            unchanged += 1

    connection.commit()
    return {
        "source_name": source_name,
        "records_seen": seen,
        "records_inserted": inserted,
        "records_updated": updated,
        "records_unchanged": unchanged,
        "unmapped_records": unmapped,
        "families": families,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize imported e-Sbírka records")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--source-name")
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.database)
        try:
            result = ingest_source_records(db, args.source_name)
        finally:
            db.close()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["unmapped_records"] == 0 else 1
    except (OSError, ValueError, sqlite3.Error, json.JSONDecodeError) as exc:
        print(f"LEGAL_GRAPH_INGEST_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
