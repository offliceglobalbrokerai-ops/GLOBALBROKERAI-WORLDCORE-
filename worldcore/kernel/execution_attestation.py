"""Ed25519 execution attestations with expiry and replay protection."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from collections.abc import Callable, Mapping
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


class ExecutionAttestationError(ValueError):
    """Invalid, expired, replayed, or untrusted execution evidence."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_NONCE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_DIGEST = re.compile(r"^[a-f0-9]{64}$")
_FIELDS = {"schema_version", "key_id", "issued_at", "expires_at", "nonce",
           "decision", "runtime_report", "signature"}


def _canonical(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ExecutionAttestationError("evidence must be finite JSON data") from exc


def _check_digest(value: Mapping[str, Any], field: str, label: str) -> None:
    digest = value.get(field)
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise ExecutionAttestationError(label + " digest is malformed")
    body = dict(value)
    del body[field]
    expected = hashlib.sha256(_canonical(body)).hexdigest()
    if not secrets.compare_digest(digest, expected):
        raise ExecutionAttestationError(label + " digest does not match contents")


class ExecutionAttestationSigner:
    """Issue signed envelopes only for approved decisions and verified reports."""

    def __init__(self, *, key_id: str, private_key: Ed25519PrivateKey) -> None:
        if not isinstance(key_id, str) or not _ID.fullmatch(key_id):
            raise ValueError("key_id must be a canonical identifier")
        if not isinstance(private_key, Ed25519PrivateKey):
            raise TypeError("private_key must be Ed25519PrivateKey")
        self.key_id = key_id
        self._private_key = private_key

    def issue(self, decision: Mapping[str, Any], runtime_report: Mapping[str, Any],
              *, ttl_seconds: int = 300, issued_at: int | None = None,
              nonce: str | None = None) -> dict[str, Any]:
        if not isinstance(decision, Mapping) or not isinstance(runtime_report, Mapping):
            raise TypeError("decision and runtime_report must be mappings")
        if decision.get("approved") is not True or decision.get("status") != "approved":
            raise ExecutionAttestationError("cannot sign a blocked execution decision")
        if runtime_report.get("verified") is not True or runtime_report.get("status") != "verified":
            raise ExecutionAttestationError("cannot sign an unverified runtime report")
        _check_digest(decision, "decision_sha256", "execution decision")
        _check_digest(runtime_report, "report_sha256", "runtime report")
        for field in ("plugin_id", "tenant_id", "artifact_sha256"):
            if not isinstance(decision.get(field), str) or not decision[field]:
                raise ExecutionAttestationError("decision is missing " + field)
        if not isinstance(runtime_report.get("pid"), int) or runtime_report["pid"] <= 0:
            raise ExecutionAttestationError("runtime report must identify a positive PID")
        if not isinstance(runtime_report.get("process_start_time_ticks"), str):
            raise ExecutionAttestationError("runtime report is missing process identity")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 3600:
            raise ValueError("ttl_seconds must be from 1 to 3600")
        issued = int(time.time()) if issued_at is None else issued_at
        if isinstance(issued, bool) or not isinstance(issued, int) or issued < 0:
            raise ValueError("issued_at must be a non-negative integer")
        nonce = nonce or secrets.token_urlsafe(24)
        if not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
            raise ValueError("nonce must be 32-128 URL-safe characters")
        body = {
            "schema_version": 1, "key_id": self.key_id, "issued_at": issued,
            "expires_at": issued + ttl_seconds, "nonce": nonce,
            "decision": dict(decision), "runtime_report": dict(runtime_report),
        }
        signature = self._private_key.sign(_canonical(body))
        return {**body, "signature": base64.b64encode(signature).decode("ascii")}


class ExecutionAttestationVerifier:
    """Verify signatures and atomically consume nonces in a durable shared store.

    consume_nonce(key_id, nonce, expires_at) must atomically persist the nonce
    until expiry and return False on replay. A process-local set is insufficient
    for a multi-worker production deployment.
    """

    def __init__(self, *, trusted_keys: Mapping[str, Ed25519PublicKey | bytes],
                 consume_nonce: Callable[[str, str, int], bool],
                 max_ttl_seconds: int = 3600, clock_skew_seconds: int = 30) -> None:
        if not callable(consume_nonce):
            raise TypeError("a durable atomic nonce-consumer callback is required")
        if not trusted_keys:
            raise ValueError("at least one trusted public key is required")
        keys: dict[str, Ed25519PublicKey] = {}
        for key_id, key in trusted_keys.items():
            if not isinstance(key_id, str) or not _ID.fullmatch(key_id):
                raise ValueError("trusted key IDs must be canonical identifiers")
            if isinstance(key, bytes):
                key = Ed25519PublicKey.from_public_bytes(key)
            if not isinstance(key, Ed25519PublicKey):
                raise TypeError("trusted keys must be Ed25519 public keys or raw bytes")
            keys[key_id] = key
        if isinstance(max_ttl_seconds, bool) or not isinstance(max_ttl_seconds, int) or not 1 <= max_ttl_seconds <= 3600:
            raise ValueError("max_ttl_seconds must be from 1 to 3600")
        if isinstance(clock_skew_seconds, bool) or not isinstance(clock_skew_seconds, int) or not 0 <= clock_skew_seconds <= 300:
            raise ValueError("clock_skew_seconds must be from 0 to 300")
        self._keys = keys
        self._consume_nonce = consume_nonce
        self.max_ttl_seconds = max_ttl_seconds
        self.clock_skew_seconds = clock_skew_seconds

    def verify(self, envelope: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        if not isinstance(envelope, Mapping) or set(envelope) != _FIELDS:
            raise ExecutionAttestationError("attestation fields do not match schema")
        if envelope.get("schema_version") != 1:
            raise ExecutionAttestationError("unsupported schema version")
        key_id = envelope.get("key_id")
        key = self._keys.get(key_id) if isinstance(key_id, str) else None
        if key is None:
            raise ExecutionAttestationError("signing key is not trusted")
        issued, expires = envelope.get("issued_at"), envelope.get("expires_at")
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in (issued, expires)):
            raise ExecutionAttestationError("timestamps are malformed")
        current = int(time.time()) if now is None else now
        if isinstance(current, bool) or not isinstance(current, int) or current < 0:
            raise ValueError("now must be a non-negative integer")
        if expires <= issued or expires - issued > self.max_ttl_seconds:
            raise ExecutionAttestationError("attestation lifetime is invalid")
        if issued > current + self.clock_skew_seconds or expires < current:
            raise ExecutionAttestationError("attestation is not currently valid")
        nonce = envelope.get("nonce")
        if not isinstance(nonce, str) or not _NONCE.fullmatch(nonce):
            raise ExecutionAttestationError("nonce is malformed")
        decision, report = envelope.get("decision"), envelope.get("runtime_report")
        if not isinstance(decision, Mapping) or not isinstance(report, Mapping):
            raise ExecutionAttestationError("evidence is malformed")
        _check_digest(decision, "decision_sha256", "execution decision")
        _check_digest(report, "report_sha256", "runtime report")
        if decision.get("approved") is not True or report.get("verified") is not True:
            raise ExecutionAttestationError("evidence does not contain passing results")
        try:
            signature = base64.b64decode(envelope["signature"], validate=True)
            signed_body = {name: envelope[name] for name in envelope if name != "signature"}
            key.verify(signature, _canonical(signed_body))
        except (ValueError, InvalidSignature, TypeError) as exc:
            raise ExecutionAttestationError("signature is invalid") from exc
        if not self._consume_nonce(key_id, nonce, expires):
            raise ExecutionAttestationError("nonce was already consumed")
        return {
            "verified": True, "key_id": key_id,
            "plugin_id": decision["plugin_id"], "tenant_id": decision["tenant_id"],
            "artifact_sha256": decision["artifact_sha256"], "pid": report["pid"],
            "process_start_time_ticks": report["process_start_time_ticks"],
            "expires_at": expires,
        }
