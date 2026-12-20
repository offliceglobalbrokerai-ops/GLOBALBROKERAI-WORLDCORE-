#!/usr/bin/env python3
"""Extract evidence-backed temporal version records from e-Sbírka dataset 001."""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

PARSER_VERSION = "1.0.0"
DATASET = "001PravniAktZneni.jsonld.gz"


def text_value(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return None


def date_value(value: Any, field: str, warnings: list[str]) -> str | None:
    raw = text_value(value)
    if raw is None:
        return None
    try:
        date.fromisoformat(raw)
    except ValueError:
        warnings.append(f"invalid ISO date in {field}: {raw}")
        return None
    return raw


def reference_iris(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for entry in value:
        if isinstance(entry, dict):
            iri = text_value(entry.get("iri") or entry.get("@id"))
            if iri:
                result.append(iri)
    return result


def normalize_version(item: dict[str, Any], dataset: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    warnings: list[str] = []
    version_iri = text_value(item.get("iri") or item.get("@id"))
    act_iri = text_value(item.get("akt-iri"))
    if not version_iri:
        return None, ["missing version IRI"]
    if not act_iri:
        warnings.append(f"{version_iri}: missing akt-iri; version cannot yet be joined to an act")

    raw_type = text_value(item.get("cis-esb-typ-znění-položka"))
    normalized_type = "consolidated" if raw_type == "KONSOL" else "other"
    effective_from = date_value(item.get("znění-datum-účinnosti-od"), "znění-datum-účinnosti-od", warnings)
    effective_to = date_value(item.get("znění-datum-účinnosti-do"), "znění-datum-účinnosti-do", warnings)
    version_id = text_value(item.get("znění-kód") or item.get("znění-id") or version_iri)

    record = {
        "source_dataset": DATASET,
        "source_version_iri": version_iri,
        "source_version_id": version_id,
        "source_act_iri": act_iri,
        "act_citation": text_value(item.get("akt-citace")),
        "promulgated_title": text_value(item.get("akt-název-vyhlášený")),
        "version_type": normalized_type,
        "source_version_type_code": raw_type,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "eli_path": text_value(item.get("znění-eli")),
        "collection_year": text_value(item.get("znění-ročník")),
        "collection_code": text_value(item.get("cis-esb-sbírka-položka")),
        "publication_status_code": text_value(item.get("cis-esb-stav-vyhlášení-aktu-položka")),
        "fragment_iris": reference_iris(item.get("právní-akt-znění-fragment")),
        "source_dataset_sha256": dataset["compressed_sha256"],
        "source_retrieved_at": dataset["imported_at"],
        "parser_version": PARSER_VERSION,
        "warnings": warnings
    }
    return record, warnings


def normalize_database(database: Path, output: Path) -> dict[str, Any]:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    output.parent.mkdir(parents=True, exist_ok=True)
    records = rejected = warning_count = 0
    warning_rows: list[dict[str, Any]] = []
    try:
        dataset = connection.execute(
            "SELECT * FROM source_datasets WHERE dataset_name = ?", (DATASET,)
        ).fetchone()
        if dataset is None:
            raise RuntimeError(f"{DATASET} is not present in the staging database")
        info = dict(dataset)
        if info["status"] != "imported":
            raise RuntimeError(f"Dataset status is not imported: {info['status']}")
        with output.open("w", encoding="utf-8", newline="\n") as stream:
            cursor = connection.execute(
                "SELECT source_item_id, payload_json FROM source_records WHERE dataset_name = ? ORDER BY source_item_id",
                (DATASET,)
            )
            for row in cursor:
                item = json.loads(row["payload_json"])
                if not isinstance(item, dict):
                    rejected += 1
                    warning_rows.append({"source_item_id": row["source_item_id"], "reason": "source item is not an object"})
                    continue
                record, warnings = normalize_version(item, info)
                if record is None:
                    rejected += 1
                    warning_rows.extend({"source_item_id": row["source_item_id"], "reason": warning} for warning in warnings)
                    continue
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                records += 1
                warning_count += len(warnings)
                warning_rows.extend({"source_version_iri": record["source_version_iri"], "reason": warning} for warning in warnings)
    finally:
        connection.close()

    report = {
        "parser_version": PARSER_VERSION,
        "source_dataset": DATASET,
        "output": str(output),
        "normalized_version_records": records,
        "rejected_records": rejected,
        "warning_count": warning_count,
        "warnings": warning_rows,
        "status": "normalized_with_rejections" if rejected else "normalized"
    }
    output.with_suffix(output.suffix + ".report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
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
