#!/usr/bin/env python3
"""Search the local SQLite staging database for text in preserved source records.

Search is deliberately lexical: it does not claim legal relevance, interpret
citations, or infer case numbers from free text. Results retain partition and
license status so callers can apply the correct access and reuse rules.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

TABLES = {
    "justice": "decisions_justice",
    "czcdc": "decisions_czcdc",
    "unclassified": "decisions_unclassified",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Text to search for")
    parser.add_argument("--db", type=Path, default=(
        Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/"
        "cz-court-decisions/judikatura-staging.sqlite3"
    ))
    parser.add_argument("--partition", choices=("all", *TABLES), default="all")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 500:
        parser.error("--limit must be between 1 and 500")
    if args.offset < 0:
        parser.error("--offset cannot be negative")
    query = args.query.strip()
    if not query:
        parser.error("query cannot be empty")

    db = args.db.expanduser().resolve()
    if not db.is_file():
        print(f"ERROR: SQLite database not found: {db}", file=sys.stderr)
        return 2

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    selected = TABLES.items() if args.partition == "all" else (
        (args.partition, TABLES[args.partition]),
    )
    results = []
    errors = []
    for partition, table in selected:
        try:
            # FTS5 is optional at SQLite build time. Fall back to a safe
            # parameterized substring search if the virtual table is absent.
            try:
                conn.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS decision_fts USING fts5("
                    "record_id UNINDEXED, partition_name UNINDEXED, raw_json)"
                )
                fts_available = True
                # Build missing FTS rows lazily. The source JSON remains the
                # authoritative record; this table is a disposable search index.
                conn.execute(
                    "INSERT INTO decision_fts(record_id,partition_name,raw_json) "
                    "SELECT d.record_id,?,d.raw_json FROM " + table + " d "
                    "WHERE NOT EXISTS (SELECT 1 FROM decision_fts f "
                    "WHERE f.record_id=d.record_id)",
                    (partition,),
                )
                conn.commit()
            except sqlite3.OperationalError:
                fts_available = False

            if fts_available:
                # Quote the complete user query as an FTS phrase. Embedded
                # double quotes are doubled to avoid changing query syntax.
                phrase = '"' + query.replace('"', '""') + '"'
                rows = conn.execute(
                    """SELECT d.record_id,d.source_file,d.source_row,
                              d.declared_license,d.commercial_status,
                              snippet(decision_fts,2,'[',']',' … ',18) AS excerpt
                       FROM decision_fts f
                       JOIN """ + table + """ d ON d.record_id=f.record_id
                       WHERE decision_fts MATCH ? AND f.partition_name=?
                       LIMIT ? OFFSET ?""",
                    (phrase, partition, args.limit, args.offset),
                ).fetchall()
            else:
                pattern = "%" + query.replace("%", "\\%").replace("_", "\\_") + "%"
                rows = conn.execute(
                    f"""SELECT record_id,source_file,source_row,declared_license,
                               commercial_status,substr(raw_json,1,700) AS excerpt
                        FROM {table} WHERE raw_json LIKE ? ESCAPE '\\'
                        LIMIT ? OFFSET ?""",
                    (pattern, args.limit, args.offset),
                ).fetchall()
            for row in rows:
                results.append({
                    "partition": partition,
                    "record_id": row["record_id"],
                    "source_file": row["source_file"],
                    "source_row": row["source_row"],
                    "declared_license": row["declared_license"],
                    "commercial_status": row["commercial_status"],
                    "excerpt": row["excerpt"],
                })
        except sqlite3.OperationalError as exc:
            errors.append(f"{partition}: {exc}")

    conn.close()
    print(json.dumps({
        "database": str(db),
        "query": query,
        "mode": "fts5_phrase_or_parameterized_substring_fallback",
        "results_count": len(results),
        "results": results,
        "errors": errors,
        "limitations": [
            "Lexical text search only; no legal interpretation or ranking.",
            "A hit is not proof that the decision is authoritative, current or applicable.",
            "Case-number, ECLI, court and statute filters require verified source-field mapping.",
            "License status is preserved per partition; commercial reuse remains subject to review."
        ],
    }, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
