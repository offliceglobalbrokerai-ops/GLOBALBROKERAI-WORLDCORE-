"""Read-only audit for temporal overlaps in the normalized legal register."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path
from typing import Any


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return len(value) == 10 and value[4] == "-" and value[7] == "-"


def audit_temporal_intervals(db: sqlite3.Connection) -> dict[str, Any]:
    rows = db.execute(
        """SELECT version_id, provision_id, valid_from, valid_to, source_uri
           FROM provision_version
           ORDER BY provision_id, valid_from, version_id"""
    ).fetchall()
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    by_provision: dict[str, list[tuple[str, str, str | None, str]]] = {}

    for row in rows:
        version_id, provision_id, start, end, source_uri = row
        version_id = str(version_id)
        provision_id = str(provision_id)
        if not _valid_date(start):
            issues.append({"version_id": version_id, "code": "valid_from_invalid", "field": str(start)})
            continue
        if end is not None and not _valid_date(end):
            issues.append({"version_id": version_id, "code": "valid_to_invalid", "field": str(end)})
            continue
        if end is not None and end <= start:
            issues.append({"version_id": version_id, "code": "interval_not_positive", "field": f"{start}/{end}"})
            continue
        by_provision.setdefault(provision_id, []).append(
            (version_id, start, end, str(source_uri or ""))
        )

    for provision_id, versions in by_provision.items():
        furthest: tuple[str, str, str | None, str] | None = None
        for current in versions:
            if furthest is not None:
                previous_end = furthest[2]
                if previous_end is None or current[1] < previous_end:
                    issues.append({
                        "provision_id": provision_id,
                        "code": "validity_intervals_overlap",
                        "field": f"{furthest[0]}|{current[0]}",
                    })
                if previous_end is None or (current[2] is not None and current[2] <= previous_end):
                    continue
            furthest = current

        if len(versions) > 1:
            for left, right in zip(versions, versions[1:]):
                if left[2] is not None and right[1] > left[2]:
                    warnings.append({
                        "provision_id": provision_id,
                        "code": "validity_gap",
                        "field": f"{left[0]}|{right[0]}",
                    })

    return {
        "versions_audited": len(rows),
        "provisions_audited": len(by_provision),
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
        "temporal_legal_completeness_proven": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit temporal legal-version intervals")
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.database)
        try:
            report = audit_temporal_intervals(db)
        finally:
            db.close()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["passed"] else 1
    except (OSError, sqlite3.Error) as exc:
        print(f"LEGAL_TEMPORAL_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
