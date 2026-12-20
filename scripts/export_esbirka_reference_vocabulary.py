#!/usr/bin/env python3
"""Export e-Sbírka code lists and CzechVOC reference data without semantic guessing."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

PARSER_VERSION = "1.0.0"


def iri_of(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in ("iri", "@id"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def references(value: Any, path: str = "$"):
    if isinstance(value, dict):
        target = iri_of(value)
        if target:
            yield path, target
        for key, child in value.items():
            yield from references(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from references(child, f"{path}[{index}]")


def export(database: Path, inventory_path: Path, output_dir: Path) -> dict[str, Any]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    names = [
        item["name"] for item in inventory.get("files", [])
        if item.get("name", "").split("C", 1)[0].isdigit()
        and 12 <= int(item["name"][:3]) <= 45
    ]
    if not names:
        raise RuntimeError("No reference vocabulary datasets 012–045 found in inventory")
    output_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    report: dict[str, Any] = {
        "parser_version": PARSER_VERSION,
        "inventory_snapshot_date": inventory.get("snapshot_date"),
        "inventory_source_index": inventory.get("source_index"),
        "datasets": []
    }
    try:
        for name in names:
            receipt = connection.execute(
                "SELECT * FROM source_datasets WHERE dataset_name=?", (name,)
            ).fetchone()
            if receipt is None:
                report["datasets"].append({"dataset_name": name, "status": "not_imported"})
                continue
            receipt = dict(receipt)
            if receipt["status"] not in ("imported", "imported_with_missing_ids"):
                report["datasets"].append({"dataset_name": name, "status": "not_imported", "source_status": receipt["status"]})
                continue
            stem = name.removesuffix(".jsonld.gz")
            raw_path = output_dir / (stem + ".raw.jsonl")
            edge_path = output_dir / (stem + ".edges.jsonl")
            count = edge_count = no_iri = 0
            rows = connection.execute(
                "SELECT source_item_id, entity_type, payload_json, payload_sha256 FROM source_records WHERE dataset_name=? ORDER BY source_item_id",
                (name,)
            )
            with raw_path.open("w", encoding="utf-8", newline="\n") as raw, edge_path.open("w", encoding="utf-8", newline="\n") as edges:
                for row in rows:
                    payload = json.loads(row["payload_json"])
                    if not isinstance(payload, dict):
                        no_iri += 1
                        continue
                    source_iri = iri_of(payload)
                    if not source_iri:
                        no_iri += 1
                    raw_record = {
                        "source_dataset": name,
                        "source_item_id": row["source_item_id"],
                        "entity_type": row["entity_type"],
                        "source_iri": source_iri,
                        "payload_sha256": row["payload_sha256"],
                        "dataset_sha256": receipt["compressed_sha256"],
                        "imported_at": receipt["imported_at"],
                        "payload": payload
                    }
                    raw.write(json.dumps(raw_record, ensure_ascii=False, separators=(",", ":")) + "\n")
                    count += 1
                    if source_iri:
                        for predicate_path, target_iri in references(payload):
                            if predicate_path == "$":
                                continue
                            edge = {
                                "edge_id": hashlib.sha256(
                                    (name + "\0" + source_iri + "\0" + predicate_path + "\0" + target_iri).encode()
                                ).hexdigest(),
                                "source_dataset": name,
                                "source_iri": source_iri,
                                "predicate_path": predicate_path,
                                "target_iri": target_iri,
                                "relationship_semantics": "unclassified_jsonld_reference",
                                "dataset_sha256": receipt["compressed_sha256"],
                                "parser_version": PARSER_VERSION
                            }
                            edges.write(json.dumps(edge, ensure_ascii=False, separators=(",", ":")) + "\n")
                            edge_count += 1
            report["datasets"].append({
                "dataset_name": name,
                "source_sha256": receipt["compressed_sha256"],
                "records_exported": count,
                "explicit_iri_edges_exported": edge_count,
                "records_without_root_iri": no_iri,
                "raw_output": str(raw_path),
                "edge_output": str(edge_path),
                "status": "exported_unclassified"
            })
    finally:
        connection.close()
    report["datasets_total"] = len(names)
    report["datasets_exported"] = sum(1 for row in report["datasets"] if row["status"] == "exported_unclassified")
    report["datasets_not_imported"] = sum(1 for row in report["datasets"] if row["status"] == "not_imported")
    (output_dir / "reference-vocabulary-export.report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, default=Path("data/source_snapshots/cz_esbirka_jsonld_inventory_2026-12-20.json"))
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = export(args.database, args.inventory, args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["datasets_not_imported"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
