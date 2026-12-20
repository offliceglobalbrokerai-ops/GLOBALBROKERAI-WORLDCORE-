#!/usr/bin/env python3
"""Inventory Parquet schemas without changing source decision records.

Writes schema-inventory.json beside the dataset. This is a discovery step:
it deliberately does not guess mappings for case numbers, courts or dates.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else (
    Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/cz-court-decisions"
)


def main() -> int:
    if not ROOT.is_dir():
        print(f"ERROR: dataset directory not found: {ROOT}", file=sys.stderr)
        return 2
    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("Missing dependency. Install with: python -m pip install pyarrow", file=sys.stderr)
        return 2

    files = sorted(ROOT.rglob("*.parquet"))
    if not files:
        print(f"ERROR: no Parquet files found below {ROOT}", file=sys.stderr)
        return 2

    partitions: dict[str, dict] = {}
    errors: list[str] = []
    for partition in ("justice", "czcdc", "unclassified"):
        selected = [
            p for p in files
            if (partition == "unclassified" and not any(x in p.parts for x in ("justice", "czcdc")))
            or (partition != "unclassified" and partition in p.parts)
        ]
        if not selected:
            continue
        schema_groups: dict[str, dict] = {}
        for file_path in selected:
            try:
                schema = pq.read_schema(file_path)
                fields = [{"name": field.name, "type": str(field.type), "nullable": field.nullable}
                          for field in schema]
                canonical = json.dumps(fields, ensure_ascii=False, sort_keys=True)
                fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                group = schema_groups.setdefault(fingerprint, {
                    "schema_sha256": fingerprint,
                    "files": 0,
                    "columns": fields,
                })
                group["files"] += 1
            except Exception as exc:
                errors.append(f"{file_path}: {type(exc).__name__}: {exc}")
        partitions[partition] = {
            "files_scanned": len(selected),
            "schema_variants": list(schema_groups.values()),
        }

    report = {
        "dataset": "overthelex/cz-court-decisions",
        "root": str(ROOT),
        "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_parquet_files": len(files),
        "partitions": partitions,
        "errors": errors,
        "mapping_policy": (
            "Column names and physical types are reported as observed. No semantic "
            "mapping or missing-value inference is performed."
        ),
    }
    output = ROOT / "schema-inventory.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
