"""Strict, source-bound JSON text extraction for court decision details.

The parser does not assume an undocumented response shape. Callers must supply
an explicit JSON Pointer map for fields whose meaning has been independently
established. It preserves raw bytes and emits labelled text for the downstream
candidate extractor; it never creates a canonical record.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


class JusticeJSONParserError(ValueError):
    """Raised when a JSON detail document is unsafe or unsupported."""


_LABELS = {
    "court_name_original": "Soud",
    "decision_date": "Datum vydání",
    "case_file_number": "Spisová značka",
    "docket_number": "Číslo jednací",
}
_DECISION_TYPES = {
    "judgment": "Rozsudek",
    "resolution": "Usnesení",
    "order": "Příkaz",
    "rozsudek": "Rozsudek",
    "usnesení": "Usnesení",
    "příkaz": "Příkaz",
}
_ALLOWED_FIELDS = frozenset((*_LABELS, "decision_type"))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise JusticeJSONParserError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise JusticeJSONParserError(f"non-standard JSON constant is not allowed: {value}")


def _check_limits(value: Any, *, max_depth: int, max_nodes: int) -> None:
    stack = [(value, 1)]
    nodes = 0
    while stack:
        current, depth = stack.pop()
        nodes += 1
        if nodes > max_nodes:
            raise JusticeJSONParserError("JSON node count exceeds configured limit")
        if depth > max_depth:
            raise JusticeJSONParserError("JSON nesting exceeds configured limit")
        if isinstance(current, dict):
            stack.extend((child, depth + 1) for child in current.values())
        elif isinstance(current, list):
            stack.extend((child, depth + 1) for child in current)


def _resolve_pointer(document: Any, pointer: str) -> Any:
    if pointer == "":
        return document
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise JusticeJSONParserError("JSON Pointer must be empty or start with '/'")
    current = document
    for raw_token in pointer[1:].split("/"):
        if "~" in raw_token.replace("~0", "").replace("~1", ""):
            raise JusticeJSONParserError("invalid JSON Pointer escape")
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise JusticeJSONParserError(f"JSON Pointer path not found: {pointer}")
            current = current[token]
        elif isinstance(current, list):
            if not token.isdigit() or (len(token) > 1 and token.startswith("0")):
                raise JusticeJSONParserError("JSON Pointer array index is invalid")
            index = int(token)
            if index >= len(current):
                raise JusticeJSONParserError(f"JSON Pointer path not found: {pointer}")
            current = current[index]
        else:
            raise JusticeJSONParserError(f"JSON Pointer path not found: {pointer}")
    return current


def parse_justice_json_document(
    raw_body: bytes,
    content_type: str,
    *,
    field_paths: dict[str, str],
    max_bytes: int = 8 * 1024 * 1024,
    max_depth: int = 32,
    max_nodes: int = 100_000,
) -> dict[str, Any]:
    """Parse bounded JSON and extract only explicitly mapped string fields.

    field_paths maps canonical candidate field names to JSON Pointers. No
    response fields are inferred, recursively searched, or guessed.
    """
    if not isinstance(raw_body, bytes) or not raw_body:
        raise JusticeJSONParserError("raw_body must be non-empty bytes")
    if not isinstance(content_type, str) or not content_type.strip():
        raise JusticeJSONParserError("content_type is required")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if not (media_type == "application/json" or
            (media_type.startswith("application/") and media_type.endswith("+json"))):
        raise JusticeJSONParserError("content type is not JSON")
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
        raise JusticeJSONParserError("max_bytes must be a positive integer")
    if len(raw_body) > max_bytes:
        raise JusticeJSONParserError("JSON document exceeds byte limit")
    if not isinstance(field_paths, dict) or not field_paths:
        raise JusticeJSONParserError("field_paths must be a non-empty object")
    if set(field_paths) - _ALLOWED_FIELDS:
        raise JusticeJSONParserError("field_paths contains an unsupported field")
    if any(not isinstance(path, str) for path in field_paths.values()):
        raise JusticeJSONParserError("every JSON Pointer must be text")

    try:
        source_text = raw_body.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise JusticeJSONParserError("JSON document must be strict UTF-8") from exc
    try:
        document = json.loads(
            source_text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except JusticeJSONParserError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise JusticeJSONParserError("malformed JSON document") from exc

    if not isinstance(document, dict):
        raise JusticeJSONParserError("top-level JSON value must be an object")
    if (
        isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 1
        or isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1
    ):
        raise JusticeJSONParserError("max_depth and max_nodes must be positive integers")
    _check_limits(document, max_depth=max_depth, max_nodes=max_nodes)

    extracted: dict[str, str] = {}
    evidence: dict[str, dict[str, str]] = {}
    for field, pointer in field_paths.items():
        value = _resolve_pointer(document, pointer)
        if not isinstance(value, str) or not value.strip():
            raise JusticeJSONParserError(f"mapped field {field!r} must resolve to non-empty text")
        value = value.strip()
        if len(value) > 10_000 or any(ord(char) < 32 and char not in "\t\n\r" for char in value):
            raise JusticeJSONParserError(f"mapped field {field!r} contains unsupported text")
        if field == "decision_type":
            normalized = _DECISION_TYPES.get(value.casefold())
            if normalized is None:
                raise JusticeJSONParserError("decision_type is not in the explicit allowlist")
            value = normalized
        extracted[field] = value
        evidence[field] = {"json_pointer": pointer}

    lines = []
    for field in ("court_name_original", "decision_date", "case_file_number", "docket_number"):
        if field in extracted:
            lines.append(f"{_LABELS[field]}: {extracted[field]}")
    if "decision_type" in extracted:
        lines.append(extracted["decision_type"])

    return {
        "parser_schema": "justice_json_parse_result_v1",
        "content_type": media_type,
        "raw_body_sha256": hashlib.sha256(raw_body).hexdigest(),
        "raw_body_bytes": len(raw_body),
        "extracted_text": "\n".join(lines),
        "extracted_fields": extracted,
        "field_evidence": evidence,
        "field_paths_explicitly_configured": True,
        "canonical_record_promotion_allowed": False,
        "legal_reuse_approved": False,
    }
