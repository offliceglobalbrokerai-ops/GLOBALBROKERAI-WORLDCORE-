# P0 Security Hardening – Branch Notes

Branch: `security/p0-hardening-20261221`

This branch contains an initial P0 hardening pass. It is intentionally separate from
`feature/asia-world-core-x` and is not merged.

## Changes

1. Global control-plane routes under `/kernel`, `/plugins`, `/intelligence`, and
   `/tasks` now require either a configured deployment API credential or an
   authenticated account with the `global_admin` role.
2. A normal account session no longer grants access to global control-plane data
   merely because the caller knows a resource ID.
3. The global task API is restricted to the global control plane. Organization task
   routes remain separately protected by account authentication and tenant membership.
4. Intelligence approval requester and decision actor IDs are derived from the
   authenticated account session, not accepted from request JSON.
5. The tenant plugin installation request now accepts publisher ID, key ID, and
   Ed25519 signature evidence and forwards these fields to the package manager.
   The package manager remains responsible for cryptographic verification and
   rejects missing or invalid signatures when signature-required mode is enabled.

## Global administrator bootstrap

Set `WORLDCORE_JURISDICTION_ADMINS` to a comma-separated list of existing active
account user IDs before starting the application. The existing jurisdiction access
bootstrap imports these IDs as global administrators. Do not use email addresses
unless they are also the actual user IDs.

Alternatively, a deployment may use the configured `WORLDCORE_API_TOKEN` as a
service-level administrative credential. Keep it outside source control and use
a secret manager or protected environment configuration.

`WORLDCORE_READ_TOKEN` remains read-only. It must not be used for writes.

## Validation still required

- Run the full test suite locally; no GitHub Actions workflow is introduced.
- Update existing API tests to authenticate as a bootstrapped global administrator
  when exercising global control-plane routes.
- Add API-level signed-install tests covering valid, missing, revoked, and tampered
  Ed25519 signatures.
- Review whether the read-only deployment token should be allowed to read every
  global dataset or should be narrowed by endpoint.
- Verify middleware behavior with both configured API tokens and account sessions.
- Perform cross-tenant tests for organization task and plugin routes.

This branch is not a production security certification. OS sandbox enforcement,
MFA, key custody/rotation, backup security, and independent penetration testing
remain separate work items.
