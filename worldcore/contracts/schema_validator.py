"""Strict Draft 2020-12 validation for CORE 1 contract instances."""

from __future__ import annotations

import json
from typing import Any

try:
    import jsonschema
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError as exc:  # pragma: no cover - depends on installation
    raise RuntimeError("CORE 1 contract validation requires the jsonschema dependency") from exc

from referencing.exceptions import Unresolvable

from .loader import ContractBundle, ContractBundleError


class ContractValidationError(ValueError):
    """Raised when a contract schema or bundle cannot be safely validated."""


def _error_location(error: jsonschema.ValidationError) -> str:
    location = "$"
    for part in error.absolute_path:
        location += f"[{part}]" if isinstance(part, int) else f".{part}"
    return location


def validate_contract(
    bundle: ContractBundle,
    contract_id: str,
    instance: Any,
) -> dict[str, Any]:
    """Validate an instance; structural PASS does not imply authorization."""
    try:
        schema = bundle.schema_for(contract_id)
        Draft202012Validator.check_schema(schema)
        # Reject non-JSON values and non-finite floats before schema validation.
        json.dumps(instance, ensure_ascii=False, allow_nan=False)
        validator = Draft202012Validator(
            schema,
            registry=bundle.reference_registry,
            format_checker=FormatChecker(),
        )
        errors = sorted(
            validator.iter_errors(instance),
            key=lambda item: (
                tuple(str(part) for part in item.absolute_path),
                item.validator or "",
                item.message,
            ),
        )
        findings = [
            {
                "code": "SCHEMA_VALIDATION_FAILED",
                "path": _error_location(error),
                "keyword": error.validator,
                "message": error.message,
            }
            for error in errors
        ]
    except (ContractBundleError, jsonschema.SchemaError, Unresolvable, TypeError, ValueError) as exc:
        raise ContractValidationError(str(exc)) from exc

    return {
        "contract_id": contract_id,
        "contract_version": bundle.entries[contract_id].get("version"),
        "schema_dialect": "2020-12",
        "schema_bundle_sha256": bundle.bundle_sha256,
        "valid": not findings,
        "status": "PASS" if not findings else "FAIL",
        "findings": findings,
        "authorization_verified": False,
        "semantic_validation_performed": False,
        "release_authorized": False,
    }
