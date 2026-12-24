"""Signed, versioned offline license revocation manifests.

A manifest is a signed snapshot. Its sequence must increase relative to the
currently installed snapshot. Rollback of the entire local database is outside
this module's guarantee and requires protected monotonic storage.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from worldcore.kernel.licensing import canonical_license_payload

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_PRODUCT_ID = "globalbrokerai.kernel"


@dataclass(frozen=True)
class LicenseRevocationVerification:
    """Bounded result from validating a signed revocation snapshot."""

    valid: bool
    reason: str
    sequence: int = 0
    revoked_license_ids: tuple[str, ...] = ()


class KernelLicenseRevocationVerifier:
    """Verify signed revocation snapshots using trusted public keys only."""

    def __init__(
        self,
        public_keys: Mapping[str, bytes],
        *,
        product_id: str = _PRODUCT_ID,
    ) -> None:
        if not isinstance(public_keys, Mapping) or not public_keys:
            raise ValueError("at least one trusted public key is required")
        if not isinstance(product_id, str) or not _IDENTIFIER.fullmatch(product_id):
            raise ValueError("product_id is invalid")
        self._keys: dict[str, Ed25519PublicKey] = {}
        for key_id, raw_key in public_keys.items():
            if (
                not isinstance(key_id, str)
                or len(key_id) > 128
                or not _IDENTIFIER.fullmatch(key_id)
                or not isinstance(raw_key, bytes)
                or len(raw_key) != 32
            ):
                raise ValueError("invalid revocation verification key")
            self._keys[key_id] = Ed25519PublicKey.from_public_bytes(raw_key)
        self._product_id = product_id

    def verify(
        self,
        document: object,
        *,
        minimum_sequence: int = 0,
        now: datetime | None = None,
    ) -> LicenseRevocationVerification:
        """Verify signature, product, timestamp, claims and monotonic sequence."""
        if (
            not isinstance(minimum_sequence, int)
            or isinstance(minimum_sequence, bool)
            or minimum_sequence < 0
        ):
            return LicenseRevocationVerification(False, "invalid_minimum_sequence")
        if not isinstance(document, dict) or set(document) != {
            "key_id", "payload", "signature"
        }:
            return LicenseRevocationVerification(False, "invalid_document")
        key_id = document.get("key_id")
        payload = document.get("payload")
        signature_text = document.get("signature")
        if not isinstance(key_id, str) or key_id not in self._keys:
            return LicenseRevocationVerification(False, "unknown_signing_key")
        if not isinstance(payload, dict):
            return LicenseRevocationVerification(False, "invalid_payload")
        if not isinstance(signature_text, str) or len(signature_text) > 256:
            return LicenseRevocationVerification(False, "invalid_signature_encoding")
        try:
            signature = base64.b64decode(signature_text, validate=True)
            self._keys[key_id].verify(
                signature, canonical_license_payload(payload)
            )
        except (binascii.Error, ValueError, TypeError, InvalidSignature):
            return LicenseRevocationVerification(False, "invalid_signature")
        if set(payload) != {
            "product_id", "sequence", "issued_at", "revoked_license_ids"
        }:
            return LicenseRevocationVerification(False, "invalid_claim_schema")
        if payload.get("product_id") != self._product_id:
            return LicenseRevocationVerification(False, "wrong_product")
        sequence = payload.get("sequence")
        if (
            not isinstance(sequence, int)
            or isinstance(sequence, bool)
            or sequence < 1
            or sequence > 9_223_372_036_854_775_807
        ):
            return LicenseRevocationVerification(False, "invalid_sequence")
        if sequence <= minimum_sequence:
            return LicenseRevocationVerification(False, "stale_sequence", sequence)
        issued_at_text = payload.get("issued_at")
        if not isinstance(issued_at_text, str) or len(issued_at_text) > 40:
            return LicenseRevocationVerification(False, "invalid_issued_at", sequence)
        try:
            issued_at = datetime.fromisoformat(
                issued_at_text.replace("Z", "+00:00")
            )
        except ValueError:
            return LicenseRevocationVerification(False, "invalid_issued_at", sequence)
        if issued_at.tzinfo is None or issued_at.utcoffset() is None:
            return LicenseRevocationVerification(False, "invalid_issued_at", sequence)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None or current.utcoffset() is None:
            return LicenseRevocationVerification(False, "invalid_verification_time", sequence)
        if issued_at.astimezone(timezone.utc) > current.astimezone(timezone.utc):
            return LicenseRevocationVerification(False, "issued_in_future", sequence)
        revoked = payload.get("revoked_license_ids")
        if (
            not isinstance(revoked, list)
            or len(revoked) > 100_000
            or any(
                not isinstance(item, str) or not item or len(item) > 160
                for item in revoked
            )
            or len(set(revoked)) != len(revoked)
        ):
            return LicenseRevocationVerification(False, "invalid_revocation_list", sequence)
        return LicenseRevocationVerification(
            True, "valid", sequence, tuple(sorted(revoked))
        )
