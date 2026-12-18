# Jurisdiction Rules Registry

## Purpose
This module stores versioned jurisdiction-specific rule records separately from jurisdiction identity metadata. It is provider-neutral and does not provide legal advice, certify compliance, calculate taxes, approve payment providers or establish permission to trade.

## Rule identity and lifecycle
A rule is identified by country, jurisdiction, rule type and stable rule ID. Categories include sales, tax, privacy, data residency, payments, consumer protection, identity/KYC, sanctions, employment and sector licensing. New versions are append-only and must have a strictly increasing version number.

Each record may carry JSON parameters, a validity interval, source reference and publisher, review timestamp and due date, reviewer, owner and notes. Active records require all source and review provenance fields. Dates must include a timezone. The system stores evidence references; it does not independently authenticate the publisher or source.

## Fail-safe evaluation
JurisdictionRuleRegistry.evaluate() returns manual_review_required when a rule is missing, unverified/reviewed rather than active, not yet effective, expired, reviewed in the future or overdue for review. Only an active record with complete provenance and a currently valid review interval can return its explicit allow or deny decision. `review_schedule(at=..., window_days=...)` reports the latest version of each rule, overdue reviews, upcoming review deadlines, missing review deadlines, expired rules and upcoming validity expirations. It is read-only and does not send notifications or modify rule status.

An allow value is a configured policy result, not a legal opinion or a guarantee of compliance. Production activation must require independent qualified review, source verification, jurisdiction ownership and an operational approval process. Do not populate production allow records from illustrative examples or assumptions.

## Security and operations
The registry is SQLite-backed, immutable by version and has no public API route in this milestone. Before exposing administration, add authenticated role checks, tenant scope where appropriate, dual control for activation, tamper-evident audit events, change approval and scheduled operational consumption of the review schedule. The report itself does not create alerts or automatically activate/deactivate rules. JSON parameters are data only and are never executed.

## Free Core guarantee
This registry is not connected to entitlement checks or the Free Core runtime. Missing, expired or unreviewed rules must not disable permanently free local-first core functionality. Regulated or commercial operations may separately require explicit policy review.

## Validation boundary
Tests are authored but have not been executed in this repository workflow. No GitHub Actions were triggered. The registry reports global_coverage_complete=false and legal_compliance_certified=false; a record count must never be presented as country coverage.
