"""Audit source-backed hierarchy links between e-Sbírka fragments.

This module validates explicit source references only. It does not derive legal
hierarchy from citation labels or invent missing parent/child relationships.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any


def _reference_ids(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        iri = value.get("iri") or value.get("@id")
        if isinstance(iri, str) and iri.strip():
            found.append(iri.strip())
        else:
            for child in value.values():
                found.extend(_reference_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_reference_ids(child))
    return found


def audit_hierarchy(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {
        str(record.get("source_iri")): record
        for record in records
        if isinstance(record.get("source_iri"), str) and record.get("source_iri").strip()
    }
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    parent_edges: dict[str, list[str]] = {}

    for record in records:
        if record.get("record_family") != "version_fragment":
            continue
        node = str(record.get("source_iri") or "<missing-source-iri>")
        refs = record.get("references") or {}
        parents = _reference_ids(refs.get("parent", []))
        parent_edges[node] = parents

        if not record.get("hierarchy"):
            warnings.append({"source_iri": node, "code": "missing_source_hierarchy_path", "field": "hierarchy"})

        for parent_id in parents:
            parent = by_id.get(parent_id)
            if parent is None:
                warnings.append({"source_iri": node, "code": "parent_not_imported", "field": parent_id})
            elif parent.get("record_family") != "version_fragment":
                issues.append({"source_iri": node, "code": "parent_reference_wrong_family", "field": parent_id})

        text_ids = _reference_ids(refs.get("text_fragment", []))
        if not text_ids:
            warnings.append({"source_iri": node, "code": "missing_text_fragment_reference", "field": "text_fragment"})
        for text_id in text_ids:
            target = by_id.get(text_id)
            if target is None:
                warnings.append({"source_iri": node, "code": "text_fragment_not_imported", "field": text_id})
            elif target.get("record_family") != "text_fragment":
                issues.append({"source_iri": node, "code": "text_reference_wrong_family", "field": text_id})

    # Detect cycles only among parent links whose endpoints are present as
    # version-fragment records. External/missing parents remain warnings above.
    state: dict[str, int] = {}
    stack: list[str] = []
    cycle_keys: set[tuple[str, ...]] = set()

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for parent in parent_edges.get(node, []):
            if parent not in parent_edges:
                continue
            if state.get(parent, 0) == 0:
                visit(parent)
            elif state.get(parent) == 1:
                start = stack.index(parent)
                cycle = tuple(sorted(stack[start:]))
                if cycle not in cycle_keys:
                    cycle_keys.add(cycle)
                    issues.append({
                        "source_iri": node,
                        "code": "hierarchy_parent_cycle",
                        "field": " -> ".join(cycle),
                    })
        stack.pop()
        state[node] = 2

    for node in sorted(parent_edges):
        if state.get(node, 0) == 0:
            visit(node)

    return {
        "version_fragments_audited": len(parent_edges),
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
    }


def audit_database(db: sqlite3.Connection, source_name: str | None = None) -> dict[str, Any]:
    query = "SELECT mapped_payload_json FROM normalized_legal_record"
    params: tuple[Any, ...] = ()
    if source_name is not None:
        query += " WHERE source_name=?"
        params = (source_name,)
    query += " ORDER BY source_name, source_record_id"
    records = [json.loads(row[0]) for row in db.execute(query, params)]
    return audit_hierarchy(records)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit e-Sbírka fragment hierarchy")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--source-name")
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.database)
        try:
            report = audit_database(db, args.source_name)
        finally:
            db.close()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["passed"] else 1
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError) as exc:
        print(f"LEGAL_HIERARCHY_AUDIT_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
