from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any


def canonical_payload(payload: dict[str, Any]) -> bytes:
    if not isinstance(payload, dict):
        raise ValueError("Webhook payload must be an object")
    try:
        return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("Webhook payload is not canonicalizable") from exc


def sign_payload(secret: bytes, payload: dict[str, Any]) -> str:
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ValueError("Webhook secret must contain at least 32 bytes")
    digest = hmac.new(secret, canonical_payload(payload), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(secret: bytes, payload: dict[str, Any], signature: str) -> bool:
    if not isinstance(signature, str) or not signature.startswith("sha256="):
        return False
    try:
        expected = sign_payload(secret, payload)
    except ValueError:
        return False
    return hmac.compare_digest(expected, signature)
