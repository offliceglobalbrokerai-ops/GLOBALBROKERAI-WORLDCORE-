"""Authenticated, versioned JSON protocol primitives for remote compute workers.

Transport security is supplied by a caller-configured mutual-TLS connection.
Messages are typed data envelopes; they never contain executable source code.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import time
from typing import Any, Mapping


PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 1_048_576
MAX_CLOCK_SKEW_SECONDS = 120


class ProtocolError(ValueError):
    """Malformed, unauthenticated, stale, or unsupported protocol message."""


def canonical_json(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ProtocolError("message must contain JSON-compatible data") from exc


def sign_message(message: Mapping[str, Any], secret: bytes) -> dict[str, Any]:
    """Return a signed envelope; secrets must be provisioned out-of-band."""
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ProtocolError("node secret must contain at least 32 bytes")
    unsigned = dict(message)
    unsigned.pop("signature", None)
    signature = hmac.new(secret, canonical_json(unsigned), hashlib.sha256).hexdigest()
    signed = dict(unsigned)
    signed["signature"] = signature
    if len(canonical_json(signed)) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message exceeds maximum size")
    return signed


def verify_message(
    message: Mapping[str, Any],
    secret: bytes,
    *,
    expected_node_id: str | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    """Verify HMAC, version, node binding, timestamp, and required envelope fields."""
    if not isinstance(secret, bytes) or len(secret) < 32:
        raise ProtocolError("node secret must contain at least 32 bytes")
    if not isinstance(message, Mapping):
        raise ProtocolError("message must be an object")
    if len(canonical_json(message)) > MAX_MESSAGE_BYTES:
        raise ProtocolError("message exceeds maximum size")
    data = dict(message)
    signature = data.pop("signature", None)
    if not isinstance(signature, str) or len(signature) != 64:
        raise ProtocolError("missing or malformed signature")
    expected = hmac.new(secret, canonical_json(data), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise ProtocolError("message authentication failed")
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version != PROTOCOL_VERSION:
        raise ProtocolError("unsupported protocol version")
    node_id = data.get("node_id")
    if not isinstance(node_id, str) or not node_id or len(node_id) > 128:
        raise ProtocolError("invalid node identity")
    if expected_node_id is not None:
        if (
            not isinstance(expected_node_id, str)
            or not expected_node_id
            or len(expected_node_id) > 128
        ):
            raise ProtocolError("invalid expected node identity")
        if node_id != expected_node_id:
            raise ProtocolError("node identity mismatch")
    timestamp = data.get("timestamp")
    if (
        isinstance(timestamp, bool)
        or not isinstance(timestamp, (int, float))
        or not math.isfinite(timestamp)
    ):
        raise ProtocolError("invalid timestamp")
    current = time.time() if now is None else now
    if (
        isinstance(current, bool)
        or not isinstance(current, (int, float))
        or not math.isfinite(current)
    ):
        raise ProtocolError("invalid verification clock")
    if abs(current - timestamp) > MAX_CLOCK_SKEW_SECONDS:
        raise ProtocolError("message timestamp outside allowed clock skew")
    nonce = data.get("nonce")
    if not isinstance(nonce, str) or not 16 <= len(nonce) <= 128:
        raise ProtocolError("invalid nonce")
    message_type = data.get("type")
    if message_type not in {"task", "result", "error", "heartbeat"}:
        raise ProtocolError("unsupported message type")
    return data
