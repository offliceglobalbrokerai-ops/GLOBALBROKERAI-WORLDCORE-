#!/usr/bin/env python3
"""Extract candidate Czech case identifiers from JSONL without inventing identities.

This is a candidate extractor, not a court-specific authoritative parser. It preserves
source strings, records JSON paths and requires later source/human verification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

# Deliberately conservative: senate + register + sequence/year, or constitutional
# court chamber/plenum form. Extend only with source-backed court-specific formats.
PATTERNS = (
    re.compile(r"(?<![\w/])(?P<raw>\d{1,3}\s+[A-Za-zÁ-ž.]{1,8}\s+\d{1,7}/\d{2,4})(?!\w)"),
    re.compile(r"(?<![\w/])(?P<raw>(?:Pl\.|[IVX]+\.)\s*ÚS\s*\d{1,6}/\d{2,4})(?!\w)", re.IGNORECASE),
)
IDENTIFIER_KEYS = {
    "spisova_znacka", "spisová značka", "case_number", "docket_number",
    "file_number", "file_reference", "cislo_jednaci", "číslo jednací",
    "ecli", "decision_id", "source_id",
}


def walk(value: Any, path: str = "$") -> Iterator[tuple[str, str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if isinstance(child, (str, int)) and str(key).casefold() in IDENTIFIER_KEYS:
                yield child_path, str(key), str(child)
            yield from walk(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, f"{path}[{index}]")
    elif isinstance(value, str):
        for pattern in PATTERNS:
            for match in pattern.finditer(value):
                yield path, "text_pattern", match.group("raw")


def classify(key: str, value: str) -> str:
    if key.casefold() == "ecli" or value.upper().startswith("ECLI:"):
        return "ecli"
    if key.casefold() in {"cislo_jednaci", "číslo jednací"}:
        return "document_reference"
    if key.casefold() in {"decision_id", "source_id"}:
        return "source_native_id"
    return "case_number"


def normalize(value: str) -> str:
    return " ".join(value.strip().split())


def make_records(row: dict[str, Any], source_id: str, source_uri: str, row_number: int) -> list[dict[str, Any]]:
    serialized = json.dumps(row, ensure_ascii=False, sort_keys=True)
    row_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    records = []
    seen: set[tuple[str, str]] = set()
    for locator, key, value in walk(row):
        original = value.strip()
        if not original:
            continue
        kind = classify(key, original)
        # Pattern matches may be repeated in a row; retain one occurrence per locator/value.
        token = (locator, original)
        if token in seen:
            continue
        seen.add(token)
        records.append({
            "identifier_record_id": f"{source_id}:{row_number}:{len(records)+1}",
            "case_id": row.get("case_id") if isinstance(row.get("case_id"), str) else None,
            "decision_id": row.get("decision_id") if isinstance(row.get("decision_id"), str) else None,
            "identifier_type": kind,
            "original_value": original,
            "normalized_search_value": normalize(original),
            "normalization_method": "trim_and_collapse_whitespace_search_only",
            "register_code": None,
            "senate_number": None,
            "sequence_number": None,
            "year_original": None,
            "year_resolved": None,
            "court_id": row.get("court_id") if isinstance(row.get("court_id"), str) else None,
            "court_name_as_published": row.get("court_name") if isinstance(row.get("court_name"), str) else None,
            "jurisdiction_id": str(row.get("jurisdiction_id") or "CZ"),
            "country_code": "CZ",
            "language": "cs",
            "source": {
                "source_id": source_id,
                "source_uri": source_uri,
                "source_record_id": str(row.get("id")) if row.get("id") is not None else None,
                "document_sha256": row_hash,
                "locator": locator,
                "source_excerpt": original
            },
            "verification_status": "unverified",
            "verification_notes": "Candidate extracted from source JSONL; verify against original source before treating as authoritative.",
            "parser_version": "0.1.0",
            "rights_status": "unknown",
            "created_at": datetime.now(timezone.utc).isoformat()
        })
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Source JSONL file")
    parser.add_argument("--output", required=True, type=Path, help="Candidate identifier JSONL output")
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--source-uri", required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows = candidates = malformed = 0
    with args.input.open(encoding="utf-8") as source, args.output.open("w", encoding="utf-8") as target:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue
            if not isinstance(row, dict):
                malformed += 1
                continue
            rows += 1
            for record in make_records(row, args.source_id, args.source_uri, line_number):
                target.write(json.dumps(record, ensure_ascii=False) + "\n")
                candidates += 1
    print(json.dumps({
        "input": str(args.input),
        "output": str(args.output),
        "source_id": args.source_id,
        "rows_read": rows,
        "candidate_identifiers_written": candidates,
        "malformed_rows": malformed,
        "verification_status": "unverified",
        "note": "Candidate extraction only; no source download or legal verification was performed."
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
