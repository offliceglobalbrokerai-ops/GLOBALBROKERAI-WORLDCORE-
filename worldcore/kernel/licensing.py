"""Offline verification of signed GLOBALBROKERAI Kernel license documents.

The distributed verifier contains public keys only. It never issues licenses,
stores private signing material, contacts a licensing server, or activates code.
"""
from __future__ import annotations

import base64
import binascii
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
from typing import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

_PRODUCT_ID = "globalbrokerai.kernel"
_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_REQUIRED_CLAIMS = {
    "license_id",
    "product_id",
    "edition",
    "issued_at",
    "not_before",
    "expires_at",
    "customer_id",
    "features",
}
_OPTIONAL_CLAIMS = {"tenant_id"}


@dataclass(frozen=True)
class LicenseVerification:
    """Safe, bounded result of an offline license verification."""

    valid: bool
    reason: str
    license_id: str | None = None
    edition: str | None = None
    customer_id: str | None = None
    tenant_id: str | None = None
    features: tuple[str, ...] = ()
    expires_at: str | None = None

    def allows(self, feature: str) -> bool:
        """Return whether this verified document grants one feature."""
        return self.valid and feature in self.features


def canonical_license_payload(payload: Mapping[str, object]) -> bytes:
    """Serialize claims deterministically for Ed25519 signature verification."""
    if not isinstance(payload, Mapping):
        raise TypeError("license payload must be a mapping")
    try:
        return json.dumps(
            dict(payload),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ValueError("license payload is not canonical JSON data") from exc


def _parse_utc(value: object) -> datetime | None:
    if not isinstance(value, str) or not value or len(value) > 40:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _valid_identifier(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= 128
        and _IDENTIFIER.fullmatch(value) is not None
    )


class KernelLicenseVerifier:
    """Verify signed license claims without network access or private keys."""

    def __init__(
        self,
        public_keys: Mapping[str, bytes],
        *,
        product_id: str = _PRODUCT_ID,
    ) -> None:
        if not isinstance(public_keys, Mapping) or not public_keys:
            raise ValueError("at least one trusted public key is required")
        if not _valid_identifier(product_id):
            raise ValueError("product_id is invalid")
        keys: dict[str, Ed25519PublicKey] = {}
        for key_id, raw_key in public_keys.items():
            if not _valid_identifier(key_id):
                raise ValueError("key identifier is invalid")
            if not isinstance(raw_key, bytes) or len(raw_key) != 32:
                raise ValueError("Ed25519 public keys must be 32 raw bytes")
            keys[key_id] = Ed25519PublicKey.from_public_bytes(raw_key)
        self._public_keys = keys
        self._product_id = product_id

    def verify(
        self,
        document: object,
        *,
        tenant_id: str | None = None,
        feature: str | None = None,
        now: datetime | None = None,
    ) -> LicenseVerification:
        """Verify signature, schema, product, validity window and requested scope."""
        if not isinstance(document, dict) or set(document) != {
            "key_id", "payload", "signature"
        }:
            return LicenseVerification(False, "invalid_document")
        key_id = document.get("key_id")
        payload = document.get("payload")
        signature_text = document.get("signature")
        if not isinstance(key_id, str) or key_id not in self._public_keys:
            return LicenseVerification(False, "unknown_signing_key")
        if not isinstance(payload, dict):
            return LicenseVerification(False, "invalid_payload")
        if not isinstance(signature_text, str) or len(signature_text) > 256:
            return LicenseVerification(False, "invalid_signature_encoding")
        try:
            signature = base64.b64decode(signature_text, validate=True)
            signed_bytes = canonical_license_payload(payload)
            self._public_keys[key_id].verify(signature, signed_bytes)
        except (binascii.Error, ValueError, TypeError):
            return LicenseVerification(False, "invalid_signature")
        except InvalidSignature:
            return LicenseVerification(False, "invalid_signature")

        keys = set(payload)
        if not _REQUIRED_CLAIMS.issubset(keys) or keys - (
            _REQUIRED_CLAIMS | _OPTIONAL_CLAIMS
        ):
            return LicenseVerification(False, "invalid_claim_schema")
        if payload.get("product_id") != self._product_id:
            return LicenseVerification(False, "wrong_product")
        for field in ("license_id", "edition", "customer_id"):
            value = payload.get(field)
            if not isinstance(value, str) or not value or len(value) > 160:
                return LicenseVerification(False, "invalid_claim_schema")
        claims_features = payload.get("features")
        if (
            not isinstance(claims_features, list)
            or len(claims_features) > 256
            or any(not _valid_identifier(item) for item in claims_features)
            or len(set(claims_features)) != len(claims_features)
        ):
            return LicenseVerification(False, "invalid_claim_schema")
        claimed_tenant = payload.get("tenant_id")
        if claimed_tenant is not None and (
            not isinstance(claimed_tenant, str)
            or not claimed_tenant
            or len(claimed_tenant) > 160
        ):
            return LicenseVerification(False, "invalid_claim_schema")
        issued_at = _parse_utc(payload.get("issued_at"))
        not_before = _parse_utc(payload.get("not_before"))
        expires_at = _parse_utc(payload.get("expires_at"))
        if (
            issued_at is None
            or not_before is None
            or expires_at is None
            or issued_at > not_before
            or not_before >= expires_at
        ):
            return LicenseVerification(False, "invalid_validity_window")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None or current.utcoffset() is None:
            return LicenseVerification(False, "invalid_verification_time")
        current = current.astimezone(timezone.utc)
        common = {
            "license_id": payload["license_id"],
            "edition": payload["edition"],
            "customer_id": payload["customer_id"],
            "tenant_id": claimed_tenant,
            "features": tuple(claims_features),
            "expires_at": expires_at.isoformat(),
        }
        if issued_at > current:
            return LicenseVerification(False, "issued_in_future", **common)
        if current < not_before:
            return LicenseVerification(False, "not_yet_valid", **common)
        if current >= expires_at:
            return LicenseVerification(False, "expired", **common)
        if claimed_tenant is not None and tenant_id != claimed_tenant:
            return LicenseVerification(False, "tenant_scope_mismatch", **common)
        if feature is not None:
            if not _valid_identifier(feature):
                return LicenseVerification(False, "invalid_feature", **common)
            if feature not in claims_features:
                return LicenseVerification(False, "feature_not_licensed", **common)
        return LicenseVerification(True, "valid", **common)



class KernelLicenseManager:
    """Fail-closed feature entitlement manager for a single Kernel installation.

    The signed license envelope is public data and may be persisted by the
    caller. Every feature check re-verifies signature and validity time.
    """

    def __init__(
        self,
        verifier: KernelLicenseVerifier,
        document: object | None = None,
        revocation_verifier: object | None = None,
        revocation_document: object | None = None,
    ) -> None:
        if not isinstance(verifier, KernelLicenseVerifier):
            raise TypeError("verifier must be a KernelLicenseVerifier")
        if revocation_verifier is not None and not callable(
            getattr(revocation_verifier, "verify", None)
        ):
            raise TypeError("revocation_verifier must provide verify()")
        self._verifier = verifier
        self._document = deepcopy(document)
        self._revocation_verifier = revocation_verifier
        self._revocation_document = None
        self._revocation_sequence = 0
        if revocation_document is not None:
            if self._revocation_verifier is None:
                self._revocation_document = deepcopy(revocation_document)
            else:
                result = self.install_revocations(revocation_document)
                if not result.valid:
                    raise ValueError(
                        f"stored revocation manifest rejected: {result.reason}"
                    )

    @property
    def has_document(self) -> bool:
        return isinstance(self._document, dict)

    def verify_document(
        self,
        document: object,
        *,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> LicenseVerification:
        """Verify a candidate and reject it if the active snapshot revokes it."""
        result = self._verifier.verify(document, tenant_id=tenant_id, now=now)
        return self._apply_revocation_check(result, now=now)

    def _apply_revocation_check(
        self, result: LicenseVerification, *, now: datetime | None = None
    ) -> LicenseVerification:
        if not result.valid or self._revocation_document is None:
            return result
        if self._revocation_verifier is None:
            return LicenseVerification(False, "revocation_verification_not_configured")
        snapshot = self._revocation_verifier.verify(
            self._revocation_document,
            minimum_sequence=self._revocation_sequence - 1,
            now=now,
        )
        if not snapshot.valid:
            return LicenseVerification(False, "revocation_manifest_invalid")
        if result.license_id in snapshot.revoked_license_ids:
            return LicenseVerification(
                False, "license_revoked", license_id=result.license_id,
                edition=result.edition, customer_id=result.customer_id,
                tenant_id=result.tenant_id, features=result.features,
                expires_at=result.expires_at,
            )
        return result

    def verify_installed_license(
        self, *, tenant_id: str | None = None, now: datetime | None = None
    ) -> LicenseVerification:
        """Verify the installed license, including its revocation state."""
        if self._document is None:
            return LicenseVerification(False, "no_license_installed")
        return self.verify_document(self._document, tenant_id=tenant_id, now=now)

    def install(
        self,
        document: object,
        *,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> LicenseVerification:
        """Accept only a currently valid signed document."""
        result = self._verifier.verify(document, tenant_id=tenant_id, now=now)
        if result.valid:
            self._document = deepcopy(document)
        return result

    def verify_revocations(self, document: object, *, now: datetime | None = None):
        """Validate a candidate snapshot without changing installed state."""
        if self._revocation_verifier is None:
            return None
        return self._revocation_verifier.verify(
            document, minimum_sequence=self._revocation_sequence, now=now
        )

    def install_revocations(self, document: object, *, now: datetime | None = None):
        """Install only a signed snapshot with a strictly increasing sequence."""
        result = self.verify_revocations(document, now=now)
        if result is not None and result.valid and self._revocation_document is not None:
            previous = self._revocation_verifier.verify(
                self._revocation_document,
                minimum_sequence=self._revocation_sequence - 1,
                now=now,
            )
            if not previous.valid:
                return type(result)(
                    False, "previous_revocation_manifest_invalid", result.sequence
                )
            if not set(previous.revoked_license_ids).issubset(
                result.revoked_license_ids
            ):
                return type(result)(
                    False, "revocation_list_rollback", result.sequence,
                    result.revoked_license_ids,
                )
        if result is not None and result.valid:
            self._revocation_document = deepcopy(document)
            self._revocation_sequence = result.sequence
        return result

    def export_revocations(self) -> dict[str, object] | None:
        """Return the public signed snapshot for durable persistence."""
        if not isinstance(self._revocation_document, dict):
            return None
        return deepcopy(self._revocation_document)

    def verify_feature(
        self,
        feature: str,
        *,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> LicenseVerification:
        """Re-check the installed license and entitlement at every operation boundary."""
        installed = self.verify_installed_license(tenant_id=tenant_id, now=now)
        if not installed.valid:
            return installed
        return self._verifier.verify(
            self._document, tenant_id=tenant_id, feature=feature, now=now
        )

    def export_document(self) -> dict[str, object] | None:
        """Return a shallow copy suitable for persistence; never expose keys."""
        if not isinstance(self._document, dict):
            return None
        return deepcopy(self._document)
