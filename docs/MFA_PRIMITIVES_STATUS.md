# MFA primitives — implementation boundary

**Status:** cryptographic primitives implemented on an isolated branch; not wired into login, not production-ready.

## Included
- AES-256-GCM encryption/decryption for TOTP secrets.
- External 32-byte key configuration through `WORLDCORE_MFA_ENCRYPTION_KEY` (URL-safe base64).
- 160-bit Base32 TOTP secret generation and RFC 6238 SHA-1 TOTP.
- Narrow verification window; successful verification returns the matched time counter.
- PBKDF2-HMAC-SHA256 salted recovery-code hashes.

## Required integration before enabling MFA
- Persist encrypted secret, enrollment state, last accepted TOTP counter, and hashed recovery codes.
- Atomically consume a TOTP counter or recovery code to prevent replay.
- Add short-lived, single-use login challenges; password verification must not issue a session for MFA-enabled accounts.
- Add enrollment confirmation, recovery, disablement, recent re-authentication, and security audit events.
- Apply MFA enforcement to privileged organization roles at the authorization boundary.
- Add deployment key backup/rotation procedures and distributed rate limiting for multi-worker deployments.

This branch does not claim MFA is enabled for any account. Existing login behavior is unchanged.
