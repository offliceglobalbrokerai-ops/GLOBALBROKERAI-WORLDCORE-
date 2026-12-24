"""Validated catalog access and request-contract checks for OMEGA capabilities.

This module deliberately validates requests only. It does not claim to execute
the 500 domain capabilities; each domain handler must be implemented separately.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping


class OmegaCapabilityError(ValueError):
    """Raised when a capability or its request contract is invalid."""


class OmegaCapabilityRegistry:
    """Read-only registry for the 500 OMEGA functions and their first subfunction."""

    def __init__(self, catalog_path: str | Path | None = None) -> None:
        self.catalog_path = Path(catalog_path) if catalog_path else (
            Path(__file__).resolve().parents[1]
            / "data" / "omega" / "master_function_catalog.json"
        )
        self._catalog: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._catalog is None:
            try:
                data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise OmegaCapabilityError("OMEGA capability catalog is unavailable or invalid") from exc
            functions = data.get("functions")
            if data.get("catalog_id") != "OMEGA_MASTER_500" or not isinstance(functions, list):
                raise OmegaCapabilityError("Unexpected OMEGA catalog schema")
            if len(functions) != 500:
                raise OmegaCapabilityError("OMEGA catalog must contain exactly 500 functions")
            ids = [item.get("function_id") for item in functions if isinstance(item, dict)]
            if len(ids) != 500 or len(set(ids)) != 500:
                raise OmegaCapabilityError("OMEGA function IDs must be unique")
            for item in functions:
                subs = item.get("subfunctions")
                if not isinstance(subs, list) or len(subs) != 2:
                    raise OmegaCapabilityError(
                        f"Function {item.get('function_id')} must define exactly two subfunctions"
                    )
                expected_ids = [f"{item['function_id']}.01", f"{item['function_id']}.02"]
                actual_ids = [sub.get("subfunction_id") for sub in subs if isinstance(sub, dict)]
                if actual_ids != expected_ids:
                    raise OmegaCapabilityError(f"Invalid subfunction IDs for {item['function_id']}")
                if subs[0].get("operation") != "validate_request":
                    raise OmegaCapabilityError(f"Unsupported request validator for {item['function_id']}")
                if subs[1].get("operation") != "validate_result":
                    raise OmegaCapabilityError(f"Unsupported result validator for {item['function_id']}")
            self._catalog = data
        return self._catalog

    def list_functions(self) -> list[dict[str, str]]:
        """Return safe catalog metadata without exposing implementation internals."""
        return [
            {
                "function_id": item["function_id"],
                "title": item["title"],
                "domain": item["domain"],
                "subfunction_id": item["subfunctions"][0]["subfunction_id"],
                "subfunction_name": item["subfunctions"][0]["name"],
                "domain_execution_status": item["subfunctions"][0]["domain_execution_status"],
            }
            for item in self._load()["functions"]
        ]

    def get_function(self, function_id: str) -> dict[str, Any]:
        normalized = str(function_id).zfill(3)
        for item in self._load()["functions"]:
            if item["function_id"] == normalized:
                return dict(item)
        raise OmegaCapabilityError(f"Unknown OMEGA function: {function_id}")

    def get_subfunction(self, function_id: str, subfunction_id: str | None = None) -> dict[str, Any]:
        function = self.get_function(function_id)
        target = subfunction_id or f"{str(function_id).zfill(3)}.01"
        for item in function["subfunctions"]:
            if item["subfunction_id"] == target:
                return dict(item)
        raise OmegaCapabilityError(f"Unknown OMEGA subfunction: {target}")

    def validate_subfunction_request(
        self, function_id: str, request: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Validate the common request envelope for a function's baseline subfunction."""
        subfunction = self.get_subfunction(function_id)
        if not isinstance(request, Mapping):
            raise OmegaCapabilityError("Request must be an object")
        required = ("request_id", "requested_by", "scope_id", "payload")
        if set(request) != set(required):
            missing = sorted(set(required) - set(request))
            extra = sorted(set(request) - set(required))
            raise OmegaCapabilityError(
                f"Invalid request fields; missing={missing}, extra={extra}"
            )
        normalized: dict[str, Any] = {}
        for key, maximum in (("request_id", 128), ("requested_by", 160), ("scope_id", 160)):
            value = request[key]
            if not isinstance(value, str) or not value.strip() or len(value) > maximum:
                raise OmegaCapabilityError(f"{key} must be a non-empty string of at most {maximum} characters")
            normalized[key] = value.strip()
        payload = request["payload"]
        if not isinstance(payload, Mapping):
            raise OmegaCapabilityError("payload must be an object")
        try:
            encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise OmegaCapabilityError("payload must contain JSON-compatible values") from exc
        if len(encoded.encode("utf-8")) > 65_536:
            raise OmegaCapabilityError("payload exceeds 65536 bytes")
        normalized["payload"] = dict(payload)
        return {
            "valid": True,
            "function_id": str(function_id).zfill(3),
            "subfunction_id": subfunction["subfunction_id"],
            "operation": subfunction["operation"],
            "normalized_request": normalized,
            "domain_execution_status": "not_implemented",
        }

    def validate_subfunction_result(
        self, function_id: str, request_id: str, scope_id: str, result: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Validate a JSON result envelope for the selected capability's .02 subfunction."""
        normalized_id = str(function_id).zfill(3)
        second = self.get_subfunction(normalized_id, f"{normalized_id}.02")
        if second.get("operation") != "validate_result":
            raise OmegaCapabilityError(f"Result validator is not registered for {normalized_id}")
        if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128:
            raise OmegaCapabilityError("request_id must be a non-empty string of at most 128 characters")
        if not isinstance(scope_id, str) or not scope_id.strip() or len(scope_id) > 160:
            raise OmegaCapabilityError("scope_id must be a non-empty string of at most 160 characters")
        if not isinstance(result, Mapping):
            raise OmegaCapabilityError("result must be an object")
        try:
            encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise OmegaCapabilityError("result must contain JSON-compatible values") from exc
        if len(encoded.encode("utf-8")) > 65_536:
            raise OmegaCapabilityError("result exceeds 65536 bytes")
        return {
            "valid": True,
            "function_id": normalized_id,
            "subfunction_id": second["subfunction_id"],
            "checks": {"object": True, "json_serializable": True, "size_limit": True},
            "request_id": request_id.strip(),
            "scope_id": scope_id.strip(),
            "domain_execution_status": "not_implemented",
        }

