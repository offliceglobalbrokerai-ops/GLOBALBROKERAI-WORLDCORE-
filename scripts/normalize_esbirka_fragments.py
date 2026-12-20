#!/usr/bin/env python3
"""Join e-Sbírka version-fragment structure (003) to fragment text objects (004)."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

PARSER_VERSION = "1.0.0"
VERSION_FRAGMENT_DATASET = "003PravniAktZneniFragment.jsonld.gz"
FRAGMENT_DATASET = "004PravniAktFragment.jsonld.gz"


def val(value: Any) -> str | int | None:
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        return value.strip() if isinstance(value, str) and value.strip() else None
    return None


def iri(value: Any) -> str | None:
    if isinstance(value, dict):
        return val(value.get("iri") or value.get("@id"))
    return val(value)


def refs(value: Any, id_key: str) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    output = []
    for item in value:
        if isinstance(item, dict):
            row = {"iri": iri(item)}
            if id_key in item:
                row[id_key] = item[id_key]
            if row["iri"] or id_key in item:
                output.append(row)
    return output


def load_dataset(connection: sqlite3.Connection, name: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row = connection.execute("SELECT * FROM source_datasets WHERE dataset_name=?", (name,)).fetchone()
    if row is None:
        raise RuntimeError(f"Required source dataset missing: {name}")
    dataset = dict(zip([x[0] for x in connection.execute("SELECT * FROM source_datasets LIMIT 0").description or []], row)) if False else dict(row)
    if dataset["status"] != "imported":
        raise RuntimeError(f"Source dataset is not imported: {name} ({dataset['status']})")
    records = connection.execute(
        "SELECT source_item_id, payload_json FROM source_records WHERE dataset_name=? ORDER BY source_item_id",
        (name,)
    ).fetchall()
    return dataset, [dict(source_item_id=r[0], payload=json.loads(r[1])) for r in records]


def normalize(database: Path, output: Path) -> dict[str, Any]:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    output.parent.mkdir(parents=True, exist_ok=True)
    warnings: list[dict[str, Any]] = []
    rejected = 0
    try:
        version_dataset, version_rows = load_dataset(connection, VERSION_FRAGMENT_DATASET)
        fragment_dataset, fragment_rows = load_dataset(connection, FRAGMENT_DATASET)
        fragment_index: dict[str, dict[str, Any]] = {}
        for row in fragment_rows:
            item = row["payload"]
            if not isinstance(item, dict):
                rejected += 1
                warnings.append({"dataset": FRAGMENT_DATASET, "source_item_id": row["source_item_id"], "reason": "not an object"})
                continue
            fragment_iri = iri(item.get("iri") or item.get("@id"))
            if not fragment_iri:
                rejected += 1
                warnings.append({"dataset": FRAGMENT_DATASET, "source_item_id": row["source_item_id"], "reason": "missing fragment IRI"})
                continue
            if fragment_iri in fragment_index:
                warnings.append({"dataset": FRAGMENT_DATASET, "source_item_id": row["source_item_id"], "reason": "duplicate fragment IRI"})
            fragment_index[fragment_iri] = item

        written = linked = orphaned = 0
        with output.open("w", encoding="utf-8", newline="\n") as stream:
            for row in version_rows:
                item = row["payload"]
                if not isinstance(item, dict):
                    rejected += 1
                    warnings.append({"dataset": VERSION_FRAGMENT_DATASET, "source_item_id": row["source_item_id"], "reason": "not an object"})
                    continue
                version_fragment_iri = iri(item.get("iri") or item.get("@id"))
                base_ref = item.get("právní-akt-fragment")
                base_iri = iri(base_ref)
                parent_iri = iri(item.get("znění-fragment-předek"))
                if not version_fragment_iri:
                    rejected += 1
                    warnings.append({"dataset": VERSION_FRAGMENT_DATASET, "source_item_id": row["source_item_id"], "reason": "missing version-fragment IRI"})
                    continue
                base_fragment = fragment_index.get(base_iri) if base_iri else None
                if base_fragment is None:
                    orphaned += 1
                    warnings.append({"source_version_fragment_iri": version_fragment_iri, "reason": "no matching base fragment record in dataset 004"})
                else:
                    linked += 1
                record = {
                    "record_type": "legal_act_version_fragment",
                    "source_version_fragment_iri": version_fragment_iri,
                    "source_version_fragment_id": val(item.get("znění-fragment-id")),
                    "parent_version_fragment_iri": parent_iri,
                    "version_fragment_citation": val(item.get("znění-fragment-citace")),
                    "version_fragment_citation_text": val(item.get("znění-fragment-citace-text")),
                    "node_label": val(item.get("znění-fragment-označení-uzlu")),
                    "node_label_text": val(item.get("znění-fragment-označení-uzlu-text")),
                    "eli_path": val(item.get("znění-fragment-eli")),
                    "source_url_path": val(item.get("znění-fragment-url")),
                    "hierarchy": val(item.get("znění-fragment-hierarchie")),
                    "hierarchy_hex": val(item.get("znění-fragment-hierarchie-hex")),
                    "different_effective_date": val(item.get("znění-fragment-odlišná-účinnost")),
                    "document_id": val(item.get("znění-fragment-dokument-id")),
                    "base_fragment_iri": base_iri,
                    "base_fragment_id": val(base_ref.get("fragment-id")) if isinstance(base_ref, dict) else None,
                    "fragment_text": val(base_fragment.get("fragment-text")) if base_fragment else None,
                    "base_fragment_type_code": val(base_fragment.get("cis-esb-typ-fragmentu-položka")) if base_fragment else None,
                    "base_fragment_type_iri": iri(base_fragment.get("cis-esb-typ-fragmentu")) if base_fragment else None,
                    "base_fragment_iri_from_dataset_004": iri(base_fragment.get("iri")) if base_fragment else None,
                    "links": refs(item.get("právní-akt-odkaz"), "odkaz-id"),
                    "comment_fragment_refs": refs(item.get("právní-akt-komentář-fragmentu"), "komentář-fragmentu-id"),
                    "binary_file_refs": refs(base_fragment.get("právní-akt-binární-soubor"), "binární-soubor-id") if base_fragment else [],
                    "source_provenance": {
                        "version_fragment_dataset": VERSION_FRAGMENT_DATASET,
                        "version_fragment_dataset_sha256": version_dataset["compressed_sha256"],
                        "fragment_dataset": FRAGMENT_DATASET,
                        "fragment_dataset_sha256": fragment_dataset["compressed_sha256"],
                        "parser_version": PARSER_VERSION
                    },
                    "link_status": "linked" if base_fragment else "unresolved"
                }
                stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                written += 1
    finally:
        connection.close()

    report = {
        "parser_version": PARSER_VERSION,
        "output": str(output),
        "version_fragment_records_written": written,
        "base_fragment_records_indexed": len(fragment_index),
        "records_linked_to_text": linked,
        "records_without_base_fragment": orphaned,
        "rejected_source_records": rejected,
        "warning_count": len(warnings),
        "warnings": warnings,
        "status": "complete" if not rejected and not orphaned else "partial"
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
    report = normalize(args.database, args.output)
    print(json.dumps({k: v for k, v in report.items() if k != "warnings"}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
