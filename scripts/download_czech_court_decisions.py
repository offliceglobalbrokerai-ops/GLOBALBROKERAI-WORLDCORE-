#!/usr/bin/env python3
"""Download the Czech Court Decisions dataset and write an auditable manifest.

Downloads source Parquet files only; it does not merge licence regimes or
claim that the source's record counts are independently verified.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from huggingface_hub import snapshot_download

REPO_ID = "overthelex/cz-court-decisions"
ROOT = Path(os.environ.get("PICO_LEGAL_DATA_DIR", "data/external/cz-court-decisions"))
EXPECTED = {
    "justice": {"rows_declared": 539_622, "license": "CC-BY-4.0"},
    "czcdc": {"rows_declared": 331_549, "license": "CC-BY-NC-SA-4.0"},
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=REPO_ID,
        repo_type="dataset",
        local_dir=str(ROOT),
        allow_patterns=["README.md", "data/**/*.parquet"],
    )

    files = []
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.suffix == ".parquet":
            files.append({
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })

    manifest = {
        "dataset": REPO_ID,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_dataset_card": "https://huggingface.co/datasets/overthelex/cz-court-decisions",
        "download_scope": "all Parquet files for justice and czcdc configurations",
        "declared_total_rows": sum(v["rows_declared"] for v in EXPECTED.values()),
        "configurations": EXPECTED,
        "downloaded_parquet_file_count": len(files),
        "downloaded_parquet_bytes": sum(item["bytes"] for item in files),
        "files": files,
        "verification": {
            "parquet_row_counts_checked": False,
            "unique_decision_count_checked": False,
            "source_licence_review_completed": False,
            "commercial_use_approved_for_all_data": False,
            "ai_training_rights_approved": False,
        },
        "handling": (
            "Keep justice and czcdc physically/logically separated. "
            "czcdc is marked CC BY-NC-SA-4.0 by the dataset card; do not use "
            "it commercially unless separate permission is obtained. "
            "Do not commit corpus payloads to the source repository."
        ),
    }
    out = ROOT / "download-manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "destination": str(ROOT.resolve()),
        "parquet_files": len(files),
        "downloaded_bytes": manifest["downloaded_parquet_bytes"],
        "declared_records": manifest["declared_total_rows"],
        "manifest": str(out.resolve()),
        "note": "Download completed; row uniqueness and legal reuse remain unverified.",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
