"""Strict validation for the provisional Czech court identity registry."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "cz_court_identity_registry_v1.schema.json"
DATA_PATH = ROOT / "data" / "justice" / "cz_court_identity_registry_v1.json"


class CourtRegistryValidationError(ValueError):
    """Raised when a court registry fails structural or integrity checks."""


def load_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def validate_registry(registry: dict[str, Any], schema: dict[str, Any] | None = None) -> list[str]:
    """Return deterministic errors; validation never promotes records."""
    schema = schema or load_schema()
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = [
        f"schema:{'/'.join(map(str, error.absolute_path))}:{error.message}"
        for error in validator.iter_errors(registry)
    ]
    records = registry.get("records", [])
    if not isinstance(records, list):
        return sorted(errors)

    seen: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            continue
        court_id = record.get("court_id")
        if not isinstance(court_id, str):
            continue
        if court_id in seen:
            errors.append(f"duplicate_court_id:{court_id}")
        seen.add(court_id)

        start, end = record.get("valid_from"), record.get("valid_to")
        try:
            if start is not None and end is not None and date.fromisoformat(start) > date.fromisoformat(end):
                errors.append(f"invalid_validity_interval:{court_id}")
        except (TypeError, ValueError):
            pass

        if record.get("identity_status") == "verified":
            sources = record.get("sources", [])
            if not any(
                isinstance(source, dict) and source.get("verification_status") == "verified"
                for source in sources
            ):
                errors.append(f"verified_identity_without_verified_source:{court_id}")

        # V1 has no evidence object for individual relationship edges.
        if record.get("predecessor_court_ids") or record.get("successor_court_ids"):
            errors.append(f"relationship_edges_require_evidence_schema_v2:{court_id}")

    return sorted(errors)


def validate_registry_or_raise(registry: dict[str, Any], schema: dict[str, Any] | None = None) -> None:
    errors = validate_registry(registry, schema)
    if errors:
        raise CourtRegistryValidationError("; ".join(errors))


def load_and_validate_registry() -> dict[str, Any]:
    registry = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_registry_or_raise(registry)
    return registry
