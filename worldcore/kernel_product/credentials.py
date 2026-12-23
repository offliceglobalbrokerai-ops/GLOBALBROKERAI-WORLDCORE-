"""Credential primitives for local Kernel Core identity integrations."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_SCRYPT_N = 1 << 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SALT_BYTES = 16
_KEY_BYTES = 32
_MAX_PASSWORD_BYTES = 1024


def _password_bytes(password: str) -> bytes:
    if not isinstance(password, str):
        raise TypeError("password must be a string")
    encoded = password.encode("utf-8")
    if len(encoded) < 12:
        raise ValueError("password must contain at least 12 UTF-8 bytes")
    if len(encoded) > _MAX_PASSWORD_BYTES:
        raise ValueError("password is too long")
    return encoded


def hash_password(password: str) -> str:
    """Return a versioned scrypt password hash suitable for database storage."""
    secret = _password_bytes(password)
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.scrypt(
        secret, salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_KEY_BYTES
    )
    salt_text = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_text = base64.urlsafe_b64encode(derived).decode("ascii")
    return "$".join(("scrypt", str(_SCRYPT_N), str(_SCRYPT_R), str(_SCRYPT_P), salt_text, hash_text))


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a stored scrypt hash; malformed or unsupported hashes fail closed."""
    try:
        secret = _password_bytes(password)
        if not isinstance(encoded_hash, str):
            return False
        algorithm, n_text, r_text, p_text, salt_text, hash_text = encoded_hash.split("$")
        if (
            algorithm != "scrypt"
            or int(n_text) != _SCRYPT_N
            or int(r_text) != _SCRYPT_R
            or int(p_text) != _SCRYPT_P
        ):
            return False
        salt = base64.b64decode(salt_text.encode("ascii"), altchars=b"-_", validate=True)
        expected = base64.b64decode(hash_text.encode("ascii"), altchars=b"-_", validate=True)
        if len(salt) != _SALT_BYTES or len(expected) != _KEY_BYTES:
            return False
        actual = hashlib.scrypt(
            secret, salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_KEY_BYTES
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False


def generate_api_token() -> str:
    """Generate a high-entropy URL-safe token; callers must show it only once."""
    return secrets.token_urlsafe(48)


def hash_api_token(token: str) -> str:
    """Return a digest for a high-entropy API token."""
    if not isinstance(token, str) or not token:
        raise ValueError("token must be a non-empty string")
    if len(token.encode("utf-8")) > 512:
        raise ValueError("token is too long")
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return "sha256$" + digest


def verify_api_token(token: str, stored_digest: str) -> bool:
    """Constant-time comparison against a stored API-token digest."""
    try:
        if not isinstance(token, str) or not token or not isinstance(stored_digest, str):
            return False
        algorithm, expected = stored_digest.split("$", 1)
        if algorithm != "sha256" or len(expected) != 64:
            return False
        int(expected, 16)
        actual = hashlib.sha256(token.encode("utf-8")).hexdigest()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, UnicodeError):
        return False
