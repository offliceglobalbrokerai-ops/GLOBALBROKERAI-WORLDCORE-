#!/usr/bin/env python3
"""Normalize official e-Sbírka act identity records from the raw SQLite staging archive.

Only fields explicitly present in the official 002PravniAkt distribution are mapped.
Dates, repeal state, provisions, versions and amendment links are not inferred here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

PARSER_VERSION = "1.0.0"
DATASET = "002PravniAkt.jsonld.gz"
SOURCE_FAMILY = "CZ_ESBIRKA"
COLLECTION_ID = "CZ_ESBIRKA_LEGAL_ACTS"


def first_text(item: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return str(value)
    return None


def normalize_act(item: dict[str, Any], dataset: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    warnings: list[str] = []
    source_id = first_text(item, "iri", "@id", "akt-iri")
    title = first_text(item, "akt-název-vyhlášený")
    act_type = first_text(item, "typ")
    if not source_id:
        return None, ["missing official act IRI"]
    if not title:
        return None, [f"{source_id}: missing akt-název-vyhlášený"]
    if not act_type:
        return None, [f"{source_id}: missing typ"]

    citation = first_text(item, "akt-citace")
    number = first_text(item, "akt-číslo-předpisu")
    year = first_text(item, "akt-rok-předpisu")
    collection_code = first_text(item, "akt-sbírka-kód")
    eli = source_id if source_id.startswith(("http://", "https://")) else None
    record_id = "CZ-ESBIRKA-" + hashlib.sha256(source_id.encode("utf-8")).hexdigest()[:24].upper()

    if not citation:
        warnings.append("official citation absent in source record")
    if not year:
        warnings.append("collection year absent in source record")

    record = {
        "record_schema_version": "1.0.0",
        "record_id": record_id,
        "jurisdiction": {"country_code": "CZ", "territorial_scope": "Czech Republic"},
        "source": {
            "family_id": SOURCE_FAMILY,
            "collection_id": COLLECTION_ID,
            "source_uri": dataset["source_url"],
            "source_record_id": source_id,
            "source_snapshot_id": dataset["compressed_sha256"],
            "retrieved_at": dataset["imported_at"],
            "source_sha256": dataset["compressed_sha256"],
            "source_status_code": None
        },
        "identity": {
            "official_title": title,
            "citation_title": citation,
            "act_type": act_type,
            "collection_code": collection_code,
            "collection_year": int(year) if year and year.isdigit() else None,
            "collection_issue": None,
            "act_number": number,
            "eli_uri": eli,
            "official_identifier": source_id,
            "language": "cs",
            "domains": []
        },
        "temporal": {
            "promulgation_date": None,
            "valid_from": None,
            "valid_to": None,
            "effective_from": None,
            "effective_to": None,
            "repeal_status": "unknown",
            "temporal_notes": ["Dates and repeal state require enrichment from the corresponding official temporal metadata datasets."]
        },
        "versions": [],
        "amendments": [],
        "provisions": [],
        "related_decisions": [],
        "ingestion": {
            "state": "parsed",
            "verification_status": "source_verified",
            "parser_version": PARSER_VERSION,
            "import_batch_id": dataset["compressed_sha256"],
            "imported_at": dataset["imported_at"],
            "validation_errors": []
        },
        "rights": {
            "status": "unknown",
            "licence": None,
            "terms_uri": None,
            "notes": "Reuse terms must be checked against the applicable official dataset terms before redistribution or commercial use."
        }
    }
    return record, warnings


def normalize_database(database: Path, output: Path) -> dict[str, Any]:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    output.parent.mkdir(parents=True, exist_ok=True)
    records = rejected = warning_count = 0
    warnings: list[dict[str, Any]] = []
    try:
        dataset = connection.execute(
            "SELECT * FROM source_datasets WHERE dataset_name = ?", (DATASET,)
        ).fetchone()
        if dataset is None:
            raise RuntimeError(f"{DATASET} is not present in the staging database")
        dataset_info = dict(dataset)
        if dataset_info["status"] != "imported":
            raise RuntimeError(f"Dataset status is not imported: {dataset_info['status']}")
        with output.open("w", encoding="utf-8", newline="\n") as stream:
            cursor = connection.execute(
                "SELECT payload_json FROM source_records WHERE dataset_name = ? ORDER BY source_item_id",
                (DATASET,)
            )
            for row in cursor:
                item = json.loads(row["payload_json"])
                if not isinstance(item, dict):
                    rejected += 1
                    warnings.append({"reason": "source item is not an object"})
                    continue
                record, item_warnings = normalize_act(item, dataset_info)
                if record is None:
                    rejected += 1
                    warnings.extend({"reason": warning} for warning in item_warnings)
                    continue
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                records += 1
                warning_count += len(item_warnings)
                warnings.extend({"record_id": record["record_id"], "reason": warning} for warning in item_warnings)
    finally:
        connection.close()

    report = {
        "parser_version": PARSER_VERSION,
        "source_dataset": DATASET,
        "output": str(output),
        "normalized_records": records,
        "rejected_records": rejected,
        "warning_count": warning_count,
        "warnings": warnings,
        "status": "normalized_with_rejections" if rejected else "normalized"
    }
    report_path = output.with_suffix(output.suffix + ".report.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = normalize_database(args.database, args.output)
    print(json.dumps({key: value for key, value in report.items() if key != "warnings"}, ensure_ascii=False, indent=2))
    return 0 if report["rejected_records"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
