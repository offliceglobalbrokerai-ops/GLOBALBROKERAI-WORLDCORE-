# Release and Security Gates

Date: 2026-12-18
Branch: `worldcore-development`

## 1. Mandatory release gates

### Source integrity
- Review the diff against the current branch head.
- Confirm no secrets, tokens, private keys, local databases or customer exports are included.
- Confirm migrations are additive or have a reviewed rollback plan.
- Confirm the release does not overwrite unrelated user work.

### Authentication and authorization
- Authentication and authorization are distinct.
- Derive principal and tenant context from the authenticated server-side session.
- Never trust user, organization, tenant or role IDs supplied only in request bodies.
- Enforce authorization at every read and write boundary.
- Deny unknown capabilities and unknown premium feature identifiers.

### Plugin and agent safety
- Treat manifests, archives, metadata and descriptions as untrusted input.
- Never import or execute plugin code inside the API process.
- Keep package registration separate from execution.
- Require explicit capability grants and re-check them at execution time.
- Require an external sandbox boundary before any third-party code execution.
- Fail closed when the configured sandbox is unavailable.
- Provide timeouts, resource limits, cancellation and audit records before enabling execution.

### Data protection
- Minimize personal data collection.
- Document purpose, retention, export and deletion.
- Do not commit credentials or production data.
- Use TLS for remote deployments and protected secret storage.
- Review external provider data handling before enabling connectors.

### Commerce
- Do not expose checkout for offerings not marked sellable.
- Verify payment-provider signatures and event idempotency.
- Reconcile payment, refund, dispute and entitlement state.
- Never grant premium access based only on a browser redirect.
- Cancellation or payment failure must not disable Free Core.

## 2. Test evidence

Required before a production claim:
- Unit tests.
- API tests.
- Database migration tests.
- Tenant-isolation tests.
- Permission-denial tests.
- Plugin archive and manifest adversarial tests.
- Payment webhook tests where commerce is enabled.
- Backup and restore test.
- Frontend build and browser smoke test.
- Dependency and secret scan.

Record command, environment, date, result and known exclusions. Authored tests that have not been executed are not test evidence.

## 3. Operational readiness

- Health and readiness checks.
- Structured logs with correlation IDs.
- Audit log integrity checks.
- Backup schedule and restore procedure.
- Incident contact and escalation path.
- Rate limits and abuse monitoring.
- Cost and usage dashboards.
- Rollback procedure.
- Support and customer communication process.

## 4. GitHub operating rules

- Target branch: `worldcore-development`.
- Do not write to `main`.
- Do not trigger or run GitHub Actions.
- Review branch head before writing and use a compare-and-swap update.
- Use a single logical commit for a coherent documentation or source batch where practical.
- Preserve Free Core and the existing local-first architecture.
