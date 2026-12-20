"""Validation for evidence-bearing Czech court relationship records."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "cz_court_relationship_v2.schema.json"
DATA_PATH = ROOT / "data" / "justice" / "cz_court_relationships_v2.json"
COURT_REGISTRY_PATH = ROOT / "data" / "justice" / "cz_court_identity_registry_v1.json"


class CourtRelationshipValidationError(ValueError):
    pass


def validate_relationships(
    payload: dict[str, Any],
    court_registry: dict[str, Any],
    schema: dict[str, Any] | None = None,
) -> list[str]:
    schema = schema or json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = [
        f"schema:{'/'.join(map(str, e.absolute_path))}:{e.message}"
        for e in validator.iter_errors(payload)
    ]
    courts = {
        row.get("court_id")
        for row in court_registry.get("records", [])
        if isinstance(row, dict) and isinstance(row.get("court_id"), str)
    }
    seen: set[str] = set()
    for rel in payload.get("relationships", []) if isinstance(payload.get("relationships"), list) else []:
        if not isinstance(rel, dict):
            continue
        rid = rel.get("relationship_id")
        if isinstance(rid, str):
            if rid in seen:
                errors.append(f"duplicate_relationship_id:{rid}")
            seen.add(rid)
        predecessor, successor = rel.get("predecessor_court_id"), rel.get("successor_court_id")
        if predecessor == successor and predecessor is not None:
            errors.append(f"self_referential_relationship:{rid}")
        for role, court_id in (("predecessor", predecessor), ("successor", successor)):
            if isinstance(court_id, str) and court_id not in courts:
                errors.append(f"unknown_{role}_court_id:{rid}:{court_id}")
        start, end = rel.get("valid_from"), rel.get("valid_to")
        try:
            if start and end and date.fromisoformat(start) > date.fromisoformat(end):
                errors.append(f"invalid_relationship_interval:{rid}")
        except (TypeError, ValueError):
            pass
        basis = rel.get("legal_basis")
        if isinstance(basis, dict):
            if rel.get("evidence_status") == "verified" and basis.get("verification_status") != "verified":
                errors.append(f"verified_edge_without_verified_legal_basis:{rid}")
            if basis.get("effective_date") and start and basis["effective_date"] != start:
                errors.append(f"legal_effective_date_mismatch:{rid}")
    return sorted(errors)


def validate_relationships_or_raise(payload: dict[str, Any], court_registry: dict[str, Any]) -> None:
    errors = validate_relationships(payload, court_registry)
    if errors:
        raise CourtRelationshipValidationError("; ".join(errors))


def load_and_validate_relationships() -> dict[str, Any]:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    courts = json.loads(COURT_REGISTRY_PATH.read_text(encoding="utf-8"))
    validate_relationships_or_raise(payload, courts)
    return payload
