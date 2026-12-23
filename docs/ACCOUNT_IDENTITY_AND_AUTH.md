# Account identity and authentication

## Implemented

- `worldcore.auth.passwords`: salted PBKDF2-HMAC-SHA256 password hashes and constant-time comparison.
- `worldcore.auth.tokens`: cryptographically random opaque secrets; only SHA-256 fingerprints are stored.
- `worldcore.auth.store`: SQLite users, sessions and one-time-token persistence.
- `worldcore.auth.users`: email normalization, unique registration and public profile operations.
- `worldcore.auth.sessions`: persistent bearer sessions, expiry and revocation.
- `worldcore.auth.email_verification`: expiring single-use email verification.
- `worldcore.auth.password_reset`: expiring single-use password recovery; password change revokes existing sessions.
- `worldcore.auth.service`: registration, login, authentication, logout, profile, verification and recovery facade.

## Security properties

Passwords are not stored in plaintext. PBKDF2-HMAC-SHA256 uses a per-password random salt and a configurable iteration count with a security floor. Public user objects exclude password hashes. Session and one-time tokens are high-entropy random values; the database stores only their SHA-256 fingerprints. Sessions expire and can be revoked. Verification and reset tokens are single-use and expire. Email uniqueness is case-insensitive.

Password policy: 12–1,024 characters. Session lifetime: 5 minutes to 30 days. Verification lifetime: 5 minutes to 7 days. Password-reset lifetime: 5 minutes to 24 hours.

## Session inventory and account-side revocation

The local account service now exposes a session inventory for an authenticated account and
user-scoped revocation of one session or all sessions. Inventory records contain only the
session identifier, creation time, expiry, revocation time and MFA-verification state; bearer
tokens and token fingerprints are never returned. Revocation is constrained in the database
query by both the authenticated user ID and the target session ID, so a guessed session ID
cannot revoke another account's session.

The HTTP API exposes:
- `GET /auth/sessions` — list the caller's sessions and identify the current session.
- `DELETE /auth/sessions/{session_id}` — revoke one of the caller's sessions.
- `POST /auth/sessions/revoke-all` — revoke every session belonging to the caller, including
  the session used to make the request.

The routes derive the account ID from the authenticated bearer session. Foreign session IDs
return the same not-found response as unknown IDs.

Device labels, last-seen telemetry, trusted-device state, refresh-token rotation and a
cross-device security notification channel are not claimed by this milestone.

## Integration boundary — not yet production-ready

This milestone provides the account service and persistence primitives, not public HTTP registration/login routes. It does not yet include browser cookie handling, rate limiting, MFA, account lockout, email/SMS delivery, OAuth, or organization authorization. Raw verification/reset tokens are returned to trusted internal callers and must only be sent through a configured delivery adapter; never expose them in public API responses or logs. No email is sent automatically.

The existing WORLDCORE operator API bearer token remains separate from end-user identity. Organization memberships are not yet bound to authenticated user IDs and existing application data is not tenant-isolated.

## Local use

```python
from worldcore.auth import AuthService
auth = AuthService("data/worldcore.db")
user = auth.register(email="user@example.com", display_name="Example User",
                     password="a-long-unique-password")
logged_in = auth.login(email="user@example.com", password="a-long-unique-password")
if logged_in:
    public_user, session_token = logged_in
    current_user = auth.authenticate(session_token)
```

Only Python's standard library and SQLite are required. No paid identity provider is required.


## Multi-factor authentication

TOTP-based MFA is implemented in source. The secret is encrypted with AES-256-GCM using an out-of-band `WORLDCORE_MFA_ENCRYPTION_KEY`; recovery codes are single-use and stored as salted PBKDF2 hashes. MFA-enabled password logins receive only a short-lived challenge, and a bearer session is issued after second-factor verification. Organization owners and administrators are limited to MFA security endpoints until enrollment is complete.

Set the encryption key before enrolling accounts:

```bash
python -c 'import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())'
```

Store the output in a protected environment secret. Do not put it in SQLite, source control, ordinary app configuration, or logs. If the key is lost, encrypted MFA secrets cannot be recovered; users must use a valid recovery/operational recovery process. Tests have been added but are not yet executed, and the feature is not production-certified.
