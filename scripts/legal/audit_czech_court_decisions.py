#!/usr/bin/env python3
"""Audit the locally downloaded Czech court-decision Parquet dataset.

Creates a SHA-256 manifest and a machine-readable audit report.
Does not modify source Parquet files.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else (
    Path.home() / "GLOBALBROKERAI-WORLDCORE-/data/legal/judikatura/cz-court-decisions"
)
EXPECTED = {
    "justice": 539_622,
    "czcdc": 331_549,
}
LICENSES = {
    "justice": "CC-BY-4.0 (verify upstream terms and preserve attribution)",
    "czcdc": "CC-BY-NC-SA-4.0 (non-commercial; exclude from commercial offering)",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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

    subsets = {}
    manifest = []
    errors = []
    for subset in EXPECTED:
        subset_files = [p for p in files if subset in p.parts]
        row_count = 0
        for path in subset_files:
            try:
                metadata = pq.ParquetFile(path).metadata
                rows = metadata.num_rows
                row_count += rows
                manifest.append({
                    "path": str(path.relative_to(ROOT)),
                    "subset": subset,
                    "rows": rows,
                    "bytes": path.stat().st_size,
                    "sha256": sha256(path),
                })
            except Exception as exc:
                errors.append(f"{path}: {type(exc).__name__}: {exc}")
        subsets[subset] = {
            "files": len(subset_files),
            "rows": row_count,
            "expected_rows": EXPECTED[subset],
            "row_count_matches_expected": row_count == EXPECTED[subset],
            "license": LICENSES[subset],
        }
        if not subset_files:
            errors.append(f"Missing Parquet files for subset: {subset}")

    report = {
        "dataset": "overthelex/cz-court-decisions",
        "source": "https://huggingface.co/datasets/overthelex/cz-court-decisions",
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "subsets": subsets,
        "total_files": len(manifest),
        "total_rows": sum(item["rows"] for item in subsets.values()),
        "errors": errors,
        "commercial_use_note": (
            "Do not commercially license the combined dataset. The dataset card has "
            "top-level CC BY-NC-SA 4.0 metadata while partition-level descriptions "
            "state justice=CC BY 4.0 and czcdc=CC BY-NC-SA 4.0. Treat this as a "
            "licensing discrepancy requiring source-level verification before any "
            "commercial use; do not assume justice is cleared solely from this label."
        ),
        "license_metadata_conflict": True,
        "license_review_required": True,
    }
    (ROOT / "sha256-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "audit-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not errors and all(x["row_count_matches_expected"] for x in subsets.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
