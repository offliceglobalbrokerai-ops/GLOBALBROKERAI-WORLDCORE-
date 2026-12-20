"""Strict structural validation for canonical court-decision candidates.

Passing this validator is not authorization to promote, redistribute, or train
on a record. Promotion is intentionally outside this module.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


class CourtDecisionSchemaError(ValueError):
    """Raised when the schema itself cannot be loaded or validated."""


DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent
    / "schemas"
    / "court_decision_record_v2.schema.json"
)


def validate_court_decision_candidate(
    record: Mapping[str, Any],
    *,
    schema_path: str | Path | None = None,
) -> dict[str, Any]:
    """Validate a candidate against JSON Schema v2 and fail closed.

    The return value always sets promotion_allowed to False. A separate,
    auditable authorization process is required for any promotion decision.
    """
    if not isinstance(record, Mapping):
        return {
            "valid": False,
            "promotion_allowed": False,
            "errors": [{"path": "$", "message": "record must be a JSON object"}],
        }

    try:
        import jsonschema
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise CourtDecisionSchemaError(
            "jsonschema dependency is required; install project dependencies"
        ) from exc

    path = Path(schema_path) if schema_path is not None else DEFAULT_SCHEMA_PATH
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
    except (OSError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
        raise CourtDecisionSchemaError(f"cannot load valid schema v2: {exc}") from exc

    validator = jsonschema.Draft202012Validator(schema)
    errors = []
    for error in sorted(
        validator.iter_errors(dict(record)),
        key=lambda item: (tuple(str(part) for part in item.absolute_path), item.message),
    ):
        location = "$"
        for part in error.absolute_path:
            location += f"[{part}]" if isinstance(part, int) else f".{part}"
        errors.append({"path": location, "message": error.message})

    # Structural validity must never be confused with legal or operational
    # authorization. This validator rejects an asserted approval as well.
    verification = record.get("verification")
    if isinstance(verification, Mapping) and verification.get("promotion_status") == "approved":
        errors.append({
            "path": "$.verification.promotion_status",
            "message": "promotion approval requires a separate authorization workflow",
        })

    return {
        "valid": not errors,
        "promotion_allowed": False,
        "schema_version": "2.0.0",
        "errors": errors,
    }
