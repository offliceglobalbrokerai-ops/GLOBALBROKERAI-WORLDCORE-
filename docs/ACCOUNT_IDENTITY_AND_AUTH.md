# Account identity and authentication

## Implemented

- `worldcore.auth.passwords`: salted PBKDF2-HMAC-SHA256 password hashes and constant-time digest comparison.
- `worldcore.auth.tokens`: cryptographically random opaque secrets; only SHA-256 fingerprints are stored.
- `worldcore.auth.store`: SQLite users, sessions and one-time-token persistence.
- `worldcore.auth.users`: email normalization, unique registration and public profile operations.
- `worldcore.auth.sessions`: persistent bearer sessions, expiry and revocation.
- `worldcore.auth.email_verification`: expiring single-use email-verification token primitive.
- `worldcore.auth.password_reset`: expiring single-use password-recovery token primitive; password change revokes existing sessions.
- `worldcore.auth.service`: registration, login, authentication, logout, profile, verification and recovery facade.
- HTTP routes: `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout`, and `PATCH /auth/profile`.
- `AuthRateLimiter`: process-local sliding-window limit applied to registration and login requests (10 attempts per client key per 60 seconds by default).

## Security properties

Passwords are not stored in plaintext. PBKDF2-HMAC-SHA256 uses a per-password random salt and a configurable iteration count with a security floor. Public user objects exclude password hashes. Session and one-time tokens are high-entropy random values; the database stores only their SHA-256 fingerprints. Sessions expire and can be revoked. Verification and reset tokens are single-use and expire. Email uniqueness is case-insensitive.

Password policy: 12–1,024 characters. Session lifetime: 5 minutes to 30 days. Verification lifetime: 5 minutes to 7 days. Password-reset lifetime: 5 minutes to 24 hours.

## Integration boundary — not production-ready

The HTTP account routes currently cover registration, login, current profile, logout and display-name update. Email-verification and password-reset token primitives exist in the internal service, but public HTTP issue/consume routes and a delivery adapter are not yet implemented. Raw verification/reset tokens must never be exposed in public API responses or logs.

The rate limiter is process-local and in-memory. It protects a single application process but does not coordinate across multiple workers or replicas; production multi-worker deployments require a shared gateway or shared rate-limit store. The limiter currently keys on the ASGI client's peer address. Reverse-proxy deployments must configure trusted proxy handling at the server boundary rather than trusting arbitrary forwarded headers.

Browser cookie/CSRF handling, MFA, account lockout, email/SMS delivery, OAuth and complete organization-membership authorization are not established by this account milestone. The existing WORLDCORE operator API bearer token remains separate from end-user identity. Do not treat account authentication alone as proof of organization membership or authorization to access organization data.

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

Only Python's standard library and SQLite are required for the account persistence primitives. The HTTP application additionally uses the repository's FastAPI dependencies.


## Account identity and session integrity hardening — 2026-12-23

- `AuthStore(":memory:")` now uses a uniquely named shared-cache SQLite database with a retained anchor connection, so independent operations in one service see the same schema and records.
- Password-reset token consumption, password-hash replacement and revocation of all active sessions execute in one `BEGIN IMMEDIATE` transaction. A reset cannot burn a valid token while leaving the password unchanged due to a later independent write.
- Public account responses continue to exclude password hashes and raw one-time tokens. Session lookup rejects expired, revoked or inactive-account sessions.

## Shared authentication rate limiting — 2026-12-23

The FastAPI application now uses a SQLite-backed sliding-window limiter stored in the application database. Separate application workers sharing the same database coordinate through transactions rather than maintaining independent in-process counters. Each registration/login attempt is checked against both the peer IP key and a SHA-256 fingerprint of the normalized email address. Raw email addresses and IP keys are not stored in the limiter table. The two keys are checked and recorded atomically; the event table is bounded and the limiter fails closed on storage errors or capacity exhaustion.

This is shared across workers only when they use the same SQLite database file on a filesystem with SQLite locking semantics. It is not a distributed limiter for independently hosted regions or unreliable network filesystems. Reverse-proxy deployments must still configure trusted proxy handling at the server boundary; forwarded headers are not trusted by this implementation.
