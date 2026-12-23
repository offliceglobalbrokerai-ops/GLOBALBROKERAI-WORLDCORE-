# WORLDCORE MFA implementation plan

**Status:** TOTP enrollment, MFA login challenge, recovery-code rotation/disable API and organization owner/admin account gating are implemented in source. Automated tests are added but not executed. Shared multi-worker rate limiting, key rotation procedure, independent security review and production readiness remain open.
**Target branch:** `worldcore-development`
**Scope:** first-party, local-first account MFA without a mandatory paid identity provider.

## Goals

- Add time-based one-time passwords (TOTP, RFC 6238) as a second factor.
- Require MFA for organization owners and administrators before granting privileged sessions.
- Let ordinary accounts opt in; support a future deployment policy that requires MFA for all accounts.
- Preserve the existing password-only flow for accounts that have not enrolled, except where an administrator policy requires MFA.
- Keep the Free Core usable with local SQLite and open-source dependencies.

## Security requirements

1. Generate secrets with a cryptographically secure random source; use at least 160 bits of entropy.
2. Encrypt TOTP secrets at rest with authenticated encryption (AES-256-GCM). The encryption key must be supplied out-of-band through `WORLDCORE_MFA_ENCRYPTION_KEY`; never store the key in SQLite, source control, ordinary application settings, logs, or API responses.
3. Refuse MFA enrollment and verification when the encryption key is absent or invalid. Never silently store plaintext secrets or silently downgrade an MFA-required login.
4. Implement RFC 6238 with HMAC-SHA1, 30-second steps, six digits, and a narrow clock-skew window. Compare codes in constant time and prevent replay of a previously accepted time-step.
5. Generate one-time recovery codes from a secure random source. Store only salted password-style hashes; each code is single-use. Show raw codes only once at generation/regeneration.
6. Password success for an MFA-enabled account must create a short-lived, single-use MFA challenge, not an authenticated bearer session. The challenge token must be random, hashed at rest, expire quickly, and be rate-limited.
7. Do not expose whether an account has MFA enabled through unauthenticated account lookup or error differences.
8. Require recent re-authentication before disabling MFA, rotating recovery codes, or changing privileged security settings.
9. Record enrollment, verification, recovery-code use, disablement, and policy changes in the security audit trail without recording passwords, TOTP values, raw recovery codes, or raw challenge tokens.
10. Add tests for RFC vectors, clock skew, replay, invalid encryption key, encrypted-at-rest storage, single-use challenges, recovery-code consumption, and privilege enforcement.

## API lifecycle

- `POST /auth/mfa/enroll`: authenticated user starts enrollment; returns a provisioning URI and a one-time display of the secret. Never enable MFA until confirmation.
- `POST /auth/mfa/confirm`: authenticated user confirms a valid TOTP; persist the encrypted secret and recovery-code hashes.
- `POST /auth/mfa/verify`: completes a pending password login challenge and issues the normal bearer session only after a valid TOTP or recovery code.
- `POST /auth/mfa/recovery-codes/rotate`: recent re-authentication required; invalidate old codes and display new codes once.
- `POST /auth/mfa/disable`: recent re-authentication plus a valid second factor required.
- `GET /auth/mfa/status`: authenticated account only; returns enabled/required status, never the secret.

## Login and authorization behavior

- Non-MFA account: retain the existing login response contract.
- MFA-enabled account: return only `mfa_required` and a short-lived challenge; do not issue an access token yet.
- Organization owner/admin: enforce MFA at the authorization boundary before allowing privileged actions. If the account has not enrolled, return a safe enrollment-required response and do not grant the privileged action.
- Do not trust client-supplied role or MFA flags. Resolve both from persisted account and organization membership state.
- Keep the operator API token separate from end-user MFA.

## Deployment and compatibility

- Add encryption-key configuration and startup diagnostics that reveal only whether configuration is valid, never the key.
- Document key backup, rotation, and recovery procedures. Losing the key must fail closed; it must not make encrypted secrets readable.
- Keep SQLite as the local default. Multi-worker and hosted deployments additionally need shared rate limiting and a shared session/challenge store; process-local throttling is not sufficient.
- No SMS dependency, paid identity provider, or GitHub Actions workflow is required.
- Preserve the existing Free Core catalogue and do not gate basic local MFA behind Premium.

## Acceptance criteria

- MFA secrets are never persisted in plaintext.
- No MFA-enabled login can receive an authenticated session from password verification alone.
- TOTP replay and recovery-code replay are rejected.
- Owner/admin actions are denied until MFA is verified.
- Existing non-MFA account behavior remains backward-compatible.
- Security tests run locally with the repository's documented test command; GitHub Actions are not required.
- Documentation explicitly distinguishes implemented, tested, and production-deployed status.


## Source implementation added

- TOTP enrollment uses 160-bit random secrets and AES-256-GCM encryption.
- The encryption key is read only from `WORLDCORE_MFA_ENCRYPTION_KEY` as URL-safe base64 for 32 random bytes; missing/invalid configuration fails closed.
- Enrollment is pending for ten minutes and requires a valid TOTP before activation.
- Password login for MFA-enabled accounts returns only a five-minute, single-use challenge; no bearer session is issued until TOTP or a one-time recovery code succeeds.
- TOTP uses six digits, 30-second steps, HMAC-SHA1 and a ±1 step window; accepted steps cannot be replayed.
- Ten random recovery codes are returned once; only salted PBKDF2 hashes are stored. Challenges lock after five failed attempts.
- Recovery-code rotation and MFA disablement require password re-authentication and a fresh TOTP. Disablement revokes existing sessions.
- API endpoints: `GET /auth/mfa/status`, `POST /auth/mfa/enroll`, `POST /auth/mfa/confirm`, `POST /auth/mfa/verify`, `POST /auth/mfa/recovery-codes/rotate`, `POST /auth/mfa/disable`.
- Tests were added but not executed. Shared multi-worker rate limiting, key rotation procedure and independent security review remain open; MFA is not yet production-certified.
