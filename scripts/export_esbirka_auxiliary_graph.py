#!/usr/bin/env python3
"""Preserve and index e-Sbírka auxiliary datasets 005–011 without guessing their schemas."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

PARSER_VERSION = "1.0.0"
DATASETS = [
    "005PravniAktKomentarFragmentu.jsonld.gz",
    "006PravniAktMetadata.jsonld.gz",
    "007PravniAktKonsolidacniVazba.jsonld.gz",
    "008PravniAktOdkaz.jsonld.gz",
    "009PravniAktSouvisejiciDokument.jsonld.gz",
    "010PravniAktBinarniSoubor.jsonld.gz",
    "011PravniAktRocnikSbirky.jsonld.gz",
]


def iri_of(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in ("iri", "@id"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    return None


def walk_references(value: Any, path: str = "$"):
    """Yield only explicit nested JSON-LD IRI objects; no inferred references."""
    if isinstance(value, dict):
        target = iri_of(value)
        if target:
            yield path, target
        for key, child in value.items():
            yield from walk_references(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk_references(child, f"{path}[{index}]")


def export(database: Path, output_dir: Path, selected: list[str] | None = None) -> dict[str, Any]:
    names = selected or DATASETS
    unknown = sorted(set(names) - set(DATASETS))
    if unknown:
        raise ValueError("Unsupported auxiliary datasets: " + ", ".join(unknown))
    output_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    summary: dict[str, Any] = {"parser_version": PARSER_VERSION, "database": str(database), "datasets": []}
    try:
        for name in names:
            receipt = connection.execute(
                "SELECT * FROM source_datasets WHERE dataset_name=?", (name,)
            ).fetchone()
            if receipt is None:
                raise RuntimeError(f"Required source dataset missing: {name}")
            receipt = dict(receipt)
            if receipt["status"] not in ("imported", "imported_with_missing_ids"):
                raise RuntimeError(f"Dataset not imported: {name} ({receipt['status']})")
            raw_path = output_dir / (name.removesuffix(".jsonld.gz") + ".raw.jsonl")
            edge_path = output_dir / (name.removesuffix(".jsonld.gz") + ".edges.jsonl")
            rows = connection.execute(
                "SELECT source_item_id, entity_type, payload_json, payload_sha256 FROM source_records WHERE dataset_name=? ORDER BY source_item_id",
                (name,)
            )
            seen = edge_count = missing_iri = 0
            with raw_path.open("w", encoding="utf-8", newline="\n") as raw, edge_path.open("w", encoding="utf-8", newline="\n") as edges:
                for row in rows:
                    payload = json.loads(row["payload_json"])
                    if not isinstance(payload, dict):
                        missing_iri += 1
                        continue
                    source_iri = iri_of(payload)
                    if source_iri is None:
                        missing_iri += 1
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
                    seen += 1
                    if source_iri:
                        for predicate_path, target_iri in walk_references(payload):
                            if predicate_path == "$":
                                continue
                            edge = {
                                "edge_id": hashlib.sha256(
                                    (name + "\0" + source_iri + "\0" + predicate_path + "\0" + target_iri).encode("utf-8")
                                ).hexdigest(),
                                "source_dataset": name,
                                "source_iri": source_iri,
                                "source_item_id": row["source_item_id"],
                                "predicate_path": predicate_path,
                                "target_iri": target_iri,
                                "relationship_semantics": "unclassified_jsonld_reference",
                                "dataset_sha256": receipt["compressed_sha256"],
                                "parser_version": PARSER_VERSION
                            }
                            edges.write(json.dumps(edge, ensure_ascii=False, separators=(",", ":")) + "\n")
                            edge_count += 1
            summary["datasets"].append({
                "dataset_name": name,
                "source_sha256": receipt["compressed_sha256"],
                "source_imported_at": receipt["imported_at"],
                "source_records_exported": seen,
                "explicit_iri_edges_exported": edge_count,
                "records_without_root_iri": missing_iri,
                "raw_output": str(raw_path),
                "edge_output": str(edge_path),
                "status": "exported_unclassified"
            })
    finally:
        connection.close()
    report_path = output_dir / "auxiliary-graph-export.report.json"
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--only", nargs="*", choices=DATASETS)
    args = parser.parse_args()
    report = export(args.database, args.output_dir, args.only)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
