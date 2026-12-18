# Global Jurisdiction Registry

## Purpose
A provider-neutral metadata layer for country and subnational jurisdictions. It is separate from the global core, customer identity, payment execution and Free Core entitlements.

## Data model
Profiles use a two-letter country code, a stable jurisdiction code (COUNTRY for the baseline or a subnational code), a monotonically increasing version, an optional ISO-8601 validity interval, a display name, a review status, locale and currency metadata, and explicit capability states for sales, payment providers, tax calculation and data residency. Unknown is never treated as available.

Versions are immutable: a change is inserted with a higher version. Duplicate or non-increasing versions and invalid validity intervals are rejected.

## Legal and evidence boundary
Metadata is not legal advice, a tax determination, payment-provider approval or proof that sales are lawful. A profile must not be promoted to active until evidence, ownership, review date and applicable legal/regulatory review are independently established. Source references are stored but are not automatically verified.

No country list is preloaded and no completeness claim is made. Registry status explicitly reports global_coverage_complete=false and legal_compliance_certified=false. Country codes are syntactically validated, not certified against a live ISO catalogue.

## Free Core invariant
Jurisdiction metadata does not participate in Free Core entitlement checks. Missing, unknown or retired commercial configuration must not disable the permanently free local-first core. This module has no payment credentials, checkout, billing provider or tax calculation engine.

## Storage and validation
SQLite schema creation is idempotent. The API is intentionally not exposed yet; authentication, authorization, tenant scope, review workflow and audited administrative routes must precede public endpoints. Tests are definitions until executed locally. No GitHub Actions workflow is required or triggered.


## Country reference catalogue

The 249-entry ISO 3166-1 alpha-2 snapshot and idempotent loader are described in [ISO_3166_COUNTRY_CATALOGUE.md](ISO_3166_COUNTRY_CATALOGUE.md). Loading is explicit; it does not happen at import time. All seeded country profiles remain unverified and commercial capabilities remain unknown.
