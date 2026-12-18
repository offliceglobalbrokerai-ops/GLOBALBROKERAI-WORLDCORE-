"""Local-first MFA primitives: RFC 6238 TOTP and AES-256-GCM secret storage.

This module deliberately does not issue sessions or implement login policy.
Callers must persist accepted TOTP counters atomically to prevent replay.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from dataclasses import dataclass
from urllib.parse import quote, urlencode

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MFA_KEY_ENV = "WORLDCORE_MFA_ENCRYPTION_KEY"
TOTP_PERIOD_SECONDS = 30
TOTP_DIGITS = 6
TOTP_ALGORITHM = "SHA1"
RECOVERY_CODE_ITERATIONS = 310_000


class MFAConfigurationError(RuntimeError):
    """Raised when MFA encryption is not configured safely."""


class MFASecretError(ValueError):
    """Raised when an encrypted MFA secret cannot be authenticated or decoded."""


def _decode_encryption_key(value: str | None) -> bytes:
    if not value:
        raise MFAConfigurationError(
            f"{MFA_KEY_ENV} must contain a URL-safe base64-encoded 32-byte key"
        )
    try:
        padded = value + ("=" * (-len(value) % 4))
        key = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise MFAConfigurationError(f"{MFA_KEY_ENV} is not valid URL-safe base64") from exc
    if len(key) != 32:
        raise MFAConfigurationError(f"{MFA_KEY_ENV} must decode to exactly 32 bytes")
    return key


@dataclass(frozen=True)
class MFASecretCipher:
    """AES-256-GCM envelope encryption using an externally supplied deployment key."""

    key: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.key, bytes) or len(self.key) != 32:
            raise MFAConfigurationError("MFA encryption key must be exactly 32 bytes")

    @classmethod
    def from_environment(cls) -> "MFASecretCipher":
        return cls(_decode_encryption_key(os.environ.get(MFA_KEY_ENV)))

    def encrypt(self, plaintext: str, *, associated_data: bytes = b"worldcore:mfa:v1") -> str:
        if not isinstance(plaintext, str) or not plaintext:
            raise ValueError("MFA plaintext must be a non-empty string")
        nonce = secrets.token_bytes(12)
        ciphertext = AESGCM(self.key).encrypt(nonce, plaintext.encode("utf-8"), associated_data)
        return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii").rstrip("=")

    def decrypt(self, envelope: str, *, associated_data: bytes = b"worldcore:mfa:v1") -> str:
        if not isinstance(envelope, str) or not envelope:
            raise MFASecretError("Invalid encrypted MFA secret")
        try:
            padded = envelope + ("=" * (-len(envelope) % 4))
            raw = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
            if len(raw) < 12 + 16:
                raise ValueError("Envelope is too short")
            plaintext = AESGCM(self.key).decrypt(raw[:12], raw[12:], associated_data)
            return plaintext.decode("utf-8")
        except Exception as exc:
            raise MFASecretError("Encrypted MFA secret failed authentication") from exc


def generate_totp_secret() -> str:
    """Generate a 160-bit TOTP secret encoded as unpadded Base32."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _decode_totp_secret(secret: str) -> bytes:
    if not isinstance(secret, str) or not secret:
        raise ValueError("TOTP secret is required")
    normalized = secret.strip().replace(" ", "").upper()
    padded = normalized + ("=" * (-len(normalized) % 8))
    try:
        decoded = base64.b32decode(padded, casefold=False)
    except Exception as exc:
        raise ValueError("TOTP secret must be valid Base32") from exc
    if len(decoded) < 16:
        raise ValueError("TOTP secret must contain at least 128 bits")
    return decoded


def totp_code(secret: str, *, timestamp: int | float | None = None,
              period: int = TOTP_PERIOD_SECONDS, digits: int = TOTP_DIGITS) -> str:
    """Return an RFC 6238 TOTP value; digits supports six or eight for test vectors."""
    if period < 1 or digits not in (6, 8):
        raise ValueError("TOTP period must be positive and digits must be 6 or 8")
    instant = time.time() if timestamp is None else timestamp
    counter = int(instant // period)
    digest = hmac.new(_decode_totp_secret(secret), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, code: str, *, timestamp: int | float | None = None,
                period: int = TOTP_PERIOD_SECONDS, window: int = 1) -> int | None:
    """Return the matching time counter, or None; caller must reject reused counters."""
    if not isinstance(code, str) or not code.isdigit() or len(code) != TOTP_DIGITS:
        return None
    if period < 1:
        raise ValueError("TOTP period must be positive")
    if window < 0 or window > 2:
        raise ValueError("TOTP window must be between zero and two steps")
    instant = time.time() if timestamp is None else timestamp
    current_counter = int(instant // period)
    for counter in range(current_counter - window, current_counter + window + 1):
        if counter < 0:
            continue
        expected = totp_code(secret, timestamp=counter * period, period=period)
        if hmac.compare_digest(expected, code):
            return counter
    return None


def provisioning_uri(secret: str, *, account_name: str, issuer: str) -> str:
    """Build an otpauth URI; callers must display it only to the authenticated owner."""
    _decode_totp_secret(secret)
    if not account_name or not issuer:
        raise ValueError("Account name and issuer are required")
    label = quote(f"{issuer}:{account_name}", safe="")
    query = urlencode({
        "secret": secret,
        "issuer": issuer,
        "algorithm": TOTP_ALGORITHM,
        "digits": TOTP_DIGITS,
        "period": TOTP_PERIOD_SECONDS,
    })
    return f"otpauth://totp/{label}?{query}"


def generate_recovery_codes(count: int = 10) -> list[str]:
    if not 1 <= count <= 20:
        raise ValueError("Recovery-code count must be between 1 and 20")
    return ["-".join(secrets.token_hex(2).upper() for _ in range(4)) for _ in range(count)]


def hash_recovery_code(code: str, *, salt: bytes | None = None) -> str:
    if not isinstance(code, str) or len(code) > 64:
        raise ValueError("Invalid recovery code")
    normalized = code.replace("-", "").replace(" ", "").upper()
    if len(normalized) != 16 or any(ch not in "0123456789ABCDEF" for ch in normalized):
        raise ValueError("Invalid recovery code")
    salt = secrets.token_bytes(16) if salt is None else salt
    if len(salt) != 16:
        raise ValueError("Recovery-code salt must be 16 bytes")
    digest = hashlib.pbkdf2_hmac(
        "sha256", normalized.encode("ascii"), salt, RECOVERY_CODE_ITERATIONS
    )
    return base64.urlsafe_b64encode(salt + digest).decode("ascii").rstrip("=")


def verify_recovery_code(code: str, encoded_hash: str) -> bool:
    try:
        padded = encoded_hash + ("=" * (-len(encoded_hash) % 4))
        raw = base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True)
        if len(raw) != 48:
            return False
        expected = hash_recovery_code(code, salt=raw[:16])
        expected_raw = base64.b64decode(
            (expected + ("=" * (-len(expected) % 4))).encode("ascii"),
            altchars=b"-_", validate=True,
        )
        return hmac.compare_digest(raw, expected_raw)
    except (ValueError, TypeError, UnicodeEncodeError):
        return False
