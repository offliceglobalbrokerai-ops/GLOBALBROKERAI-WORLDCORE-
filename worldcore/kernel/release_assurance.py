"""Cryptographically verified evidence gate for WORLDCORE Kernel releases.

This gate verifies signed release evidence; it does not run tests, inspect binaries,
or certify that a deployment is secure. Evidence issuers remain accountable for
the accuracy of the attestations they sign.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Iterable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


_RELEASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_CONTROL_ID = re.compile(r"^[a-z][a-z0-9_]{2,63}$")

# Independent evidence is mandatory for controls whose failure could expose
# customer workloads or invalidate a production security claim.
REQUIRED_PRODUCTION_CONTROLS: dict[str, bool] = {
    "unit_integration_tests": False,
    "sandbox_isolation": True,
    "tenant_isolation": True,
    "dependency_sbom_audit": False,
    "reproducible_signed_build": False,
    "backup_restore_drill": False,
    "load_and_recovery_test": False,
    "license_ip_review": False,
    "independent_security_assessment": True,
}


class ReleaseEvidenceError(ValueError):
    """Raised when release evidence is malformed or ambiguous."""


@dataclass(frozen=True)
class TrustedEvidenceKey:
    """An Ed25519 public key trusted to sign release evidence."""

    key_id: str
    issuer: str
    public_key: bytes
    independent: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.key_id, str) or not self.key_id.strip():
            raise ValueError("key_id must be a non-empty string")
        if not isinstance(self.issuer, str) or not self.issuer.strip():
            raise ValueError("issuer must be a non-empty string")
        if not isinstance(self.public_key, bytes) or len(self.public_key) != 32:
            raise ValueError("Ed25519 public_key must contain exactly 32 bytes")
        if not isinstance(self.independent, bool):
            raise ValueError("independent must be a boolean")


@dataclass(frozen=True)
class ReleaseEvidence:
    """Signed statement about one control for one release and environment."""

    control_id: str
    result: str
    artifact_sha256: str
    issued_at: str
    expires_at: str
    environment: str
    scope: tuple[str, ...]
    issuer: str
    key_id: str
    signature_b64: str

    def __post_init__(self) -> None:
        if not isinstance(self.control_id, str) or not _CONTROL_ID.fullmatch(self.control_id):
            raise ValueError("control_id must be a canonical lowercase identifier")
        if self.result not in {"passed", "failed"}:
            raise ValueError("result must be passed or failed")
        if not isinstance(self.artifact_sha256, str) or not _SHA256.fullmatch(self.artifact_sha256):
            raise ValueError("artifact_sha256 must be a lowercase SHA-256 hex digest")
        if self.environment not in {"staging", "production"}:
            raise ValueError("environment must be staging or production")
        if (
            isinstance(self.scope, (str, bytes))
            or not isinstance(self.scope, tuple)
            or not self.scope
            or any(not isinstance(item, str) or not item.strip() for item in self.scope)
            or len(set(self.scope)) != len(self.scope)
        ):
            raise ValueError("scope must be a non-empty tuple of unique strings")
        for name in ("issuer", "key_id", "signature_b64"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        _parse_timestamp(self.issued_at, "issued_at")
        _parse_timestamp(self.expires_at, "expires_at")

    def signing_payload(self) -> bytes:
        """Return the canonical UTF-8 bytes that the issuer must sign."""
        document = {
            "artifact_sha256": self.artifact_sha256,
            "control_id": self.control_id,
            "environment": self.environment,
            "expires_at": _parse_timestamp(self.expires_at, "expires_at").isoformat(),
            "issued_at": _parse_timestamp(self.issued_at, "issued_at").isoformat(),
            "issuer": self.issuer,
            "key_id": self.key_id,
            "result": self.result,
            "scope": sorted(self.scope),
        }
        return json.dumps(
            document, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")


def _parse_timestamp(value: str, name: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be a timezone-aware ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must include a UTC offset")
    return parsed.astimezone(UTC)


class KernelReleaseGate:
    """Fail-closed production gate backed by trusted Ed25519 issuer keys."""

    def __init__(
        self,
        trusted_keys: Iterable[TrustedEvidenceKey],
        *,
        required_controls: dict[str, bool] | None = None,
    ) -> None:
        keys: dict[str, TrustedEvidenceKey] = {}
        for key in trusted_keys:
            if not isinstance(key, TrustedEvidenceKey):
                raise TypeError("trusted_keys must contain TrustedEvidenceKey values")
            if key.key_id in keys:
                raise ValueError(f"duplicate trusted key_id: {key.key_id}")
            keys[key.key_id] = key
        controls = dict(REQUIRED_PRODUCTION_CONTROLS if required_controls is None else required_controls)
        if not controls or any(
            not isinstance(name, str)
            or not _CONTROL_ID.fullmatch(name)
            or not isinstance(independent, bool)
            for name, independent in controls.items()
        ):
            raise ValueError("required_controls must map canonical control IDs to booleans")
        self._trusted_keys = keys
        self.required_controls = controls

    def evaluate(
        self,
        release_id: str,
        evidence: Iterable[ReleaseEvidence],
        *,
        environment: str = "production",
        now: datetime | None = None,
    ) -> dict[str, object]:
        """Verify all required evidence and return a deterministic gate report."""
        if not isinstance(release_id, str) or not _RELEASE_ID.fullmatch(release_id):
            raise ValueError("release_id must be a canonical identifier of at most 64 characters")
        if environment not in {"staging", "production"}:
            raise ValueError("environment must be staging or production")
        instant = now or datetime.now(UTC)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        instant = instant.astimezone(UTC)

        records: dict[str, ReleaseEvidence] = {}
        for item in evidence:
            if not isinstance(item, ReleaseEvidence):
                raise TypeError("evidence must contain ReleaseEvidence values")
            if item.control_id in records:
                raise ReleaseEvidenceError(f"duplicate evidence for control: {item.control_id}")
            records[item.control_id] = item

        blockers: list[str] = []
        passed: list[str] = []
        for control_id, requires_independent in sorted(self.required_controls.items()):
            item = records.get(control_id)
            if item is None:
                blockers.append(f"{control_id}:missing")
                continue
            if item.environment != environment:
                blockers.append(f"{control_id}:environment_mismatch")
                continue
            if item.result != "passed":
                blockers.append(f"{control_id}:evidence_failed")
                continue
            if "worldcore-kernel" not in item.scope or f"release:{release_id}" not in item.scope:
                blockers.append(f"{control_id}:scope_mismatch")
                continue

            issued_at = _parse_timestamp(item.issued_at, "issued_at")
            expires_at = _parse_timestamp(item.expires_at, "expires_at")
            if issued_at > instant:
                blockers.append(f"{control_id}:issued_in_future")
                continue
            if expires_at <= instant or expires_at <= issued_at:
                blockers.append(f"{control_id}:expired_or_invalid_validity")
                continue

            trusted = self._trusted_keys.get(item.key_id)
            if trusted is None:
                blockers.append(f"{control_id}:untrusted_signing_key")
                continue
            if trusted.issuer != item.issuer:
                blockers.append(f"{control_id}:issuer_mismatch")
                continue
            if requires_independent and not trusted.independent:
                blockers.append(f"{control_id}:independent_issuer_required")
                continue
            try:
                signature = base64.b64decode(item.signature_b64, validate=True)
                Ed25519PublicKey.from_public_bytes(trusted.public_key).verify(
                    signature, item.signing_payload()
                )
            except (ValueError, binascii.Error, InvalidSignature):
                blockers.append(f"{control_id}:invalid_signature")
                continue
            passed.append(control_id)

        unknown = sorted(set(records) - set(self.required_controls))
        blockers.extend(f"{control_id}:unknown_control" for control_id in unknown)
        approved = not blockers and len(passed) == len(self.required_controls)
        return {
            "release_id": release_id,
            "environment": environment,
            "status": "approved" if approved else "blocked",
            "approved": approved,
            "required_controls": sorted(self.required_controls),
            "passed_controls": sorted(passed),
            "blockers": sorted(blockers),
            "evidence_count": len(records),
            "trusted_key_count": len(self._trusted_keys),
            "evidence_integrity": "ed25519_verified",
            "limitations": [
                "The gate verifies signed attestations; it does not execute tests.",
                "The gate does not inspect binaries or independently validate issuer claims.",
                "Approval is not a security certification or a valuation guarantee.",
            ],
        }


def sha256_file_bytes(content: bytes) -> str:
    """Return a content digest suitable for binding evidence to an artifact."""
    if not isinstance(content, bytes):
        raise TypeError("content must be bytes")
    return hashlib.sha256(content).hexdigest()
