"""OAuth 2.0 Authorization Code + PKCE primitives.

Provider registration, redirect handling, token exchange, encrypted token
storage and revocation must be implemented/configured by the deployment.
This module deliberately never stores client secrets or access tokens.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@dataclass(frozen=True)
class OAuthAttempt:
    state: str
    code_verifier: str
    code_challenge: str
    code_challenge_method: str = "S256"


def create_oauth_attempt() -> OAuthAttempt:
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return OAuthAttempt(
        state=secrets.token_urlsafe(32),
        code_verifier=verifier,
        code_challenge=challenge,
    )


def validate_oauth_state(expected: str, received: str) -> bool:
    if not expected or not received:
        return False
    return hmac.compare_digest(expected, received)


def validate_redirect_uri(registered: str, received: str) -> bool:
    """Require exact redirect URI equality; no wildcard or prefix matching."""
    return bool(registered) and hmac.compare_digest(registered, received)
