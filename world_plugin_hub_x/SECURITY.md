# Security, trust and compliance boundaries

## Non-negotiable controls

- MFA for privileged accounts and high-risk actions.
- Secure password hashing, session rotation and revocation.
- Tenant isolation enforced server-side.
- Least-privilege roles and deny-by-default capabilities.
- Rate limits, abuse detection and bot controls.
- Audit trails for account, permission, payment and moderation events.
- Encryption in transit and at rest using managed keys in production.
- Backups with tested restore and retention policies.
- Dependency, container and secret scanning in CI.
- Incident response and vulnerability disclosure process.

## Marketplace trust

- Verify business and seller identity according to risk and law.
- Screen listings, prohibited services and suspicious behaviour.
- Use evidence-based reviews; detect review manipulation.
- Provide transparent cancellation, refund and dispute procedures.
- Never present unverified users as certified professionals.
- Separate skill assessment from paid job access.
- Do not allow fake jobs, fake scarcity or guaranteed-income marketing.

## Payments

The platform should initially use licensed payment providers for checkout, KYC/AML where applicable, card handling and payouts. Do not store raw card details or represent an internal balance as a regulated wallet. Payment flows, escrow-like arrangements, stored value, money transmission and cross-border payouts require specialist legal and provider review in each market.

## Work and education

Employment classification, worker protections, tax reporting, consumer rights, education claims and certification recognition vary by country. Do not label every task as self-employment or promise that course completion guarantees work.

## Cloud, servers and VPN

- Provider terms and acceptable-use policies must be enforced.
- Apply abuse reporting and suspension workflows.
- Define data residency, backup, deletion and incident response.
- VPN claims must be technically substantiated; do not promise absolute anonymity.
- Compute and hosting products need isolation, patching, DDoS controls and resource quotas.

## Plugins

A plugin manifest and application-level permission grant are not a sandbox. Keep third-party code inert until a reviewed OS-level sandbox enforces filesystem, network, syscall and resource limits. Require publisher identity, package signatures, provenance, malware scanning, version pinning and rollback.

## Privacy

Collect the minimum data needed. Define purpose, lawful basis, retention and deletion. Provide access/export and deletion workflows. Do not infer sensitive traits or use private content for demand profiling without a valid legal basis and transparent user controls.

## Launch gate

A country or feature may launch only after product, security, privacy, payments, tax and legal owners approve its availability. This document is an engineering checklist, not legal advice or proof of compliance.
