"""Opaque random credentials and one-way token fingerprints."""
import hashlib
import secrets

def new_secret() -> str:
    return secrets.token_urlsafe(32)

def token_digest(token: str) -> str:
    if not isinstance(token, str) or not token:
        raise ValueError("Token must be a non-empty string")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
