"""Password hashing using the Python standard library only."""
from __future__ import annotations
import hashlib, hmac, secrets

_ALGORITHM = "pbkdf2_sha256"
_DEFAULT_ITERATIONS = 600_000

def validate_password(password: str) -> None:
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        raise ValueError("Password must contain 12 to 1,024 characters")

def hash_password(password: str, *, iterations: int = _DEFAULT_ITERATIONS) -> str:
    validate_password(password)
    if iterations < 100_000:
        raise ValueError("PBKDF2 iteration count is below the security minimum")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "{}|{}|{}|{}".format(_ALGORITHM, iterations, salt.hex(), digest.hex())

def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, raw_iterations, raw_salt, raw_digest = encoded.split("|", 3)
        iterations = int(raw_iterations)
        salt, expected = bytes.fromhex(raw_salt), bytes.fromhex(raw_digest)
        if algorithm != _ALGORITHM or not 100_000 <= iterations <= 5_000_000 or len(salt) != 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (AttributeError, TypeError, ValueError):
        return False
