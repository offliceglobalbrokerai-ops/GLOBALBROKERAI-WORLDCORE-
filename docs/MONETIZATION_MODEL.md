# WORLDCORE monetization model

## Product rule

The permanent local Free Core is the acquisition and trust layer. Premium is an
optional set of independently licensed capabilities. A customer must be able to
continue using the Free Core if a subscription expires, a payment provider is
unavailable, or no account is connected.

## Packaging

| Package | Intended audience | Scope |
|---|---|---|
| Free Core | Individuals, evaluators, small local deployments | Local kernel, SQLite, core tasks, local Ollama, IDE dashboard, basic PICO, intelligence records/graph/discovery and CSV exchange |
| Intelligence add-ons | Analysts and data teams | Reviewed live connectors, semantic search, cross-source resolution |
| Collaboration | Companies and project teams | Team workspaces, multi-user roles and tenant separation |
| Managed execution | Organizations needing hosted operation | Hosted runtime, operations, service-level commitments and managed backups |
| Advanced analytics | Professional users and organizations | Advanced analytics and reporting capabilities |

Packages are product proposals, not currently purchasable plans. Features must not
be advertised as production-ready until their implementation and security review
are complete.

## Monetization principles

1. Keep each Premium capability independently identifiable and grantable.
2. Prefer monthly and annual subscriptions for continuously operated services.
3. Consider one-time commercial licences for self-hosted add-ons only when support,
   update rights, and licence scope are clearly defined.
4. Price hosted execution separately because it creates ongoing infrastructure,
   support, and data-protection costs.
5. Offer company plans based on seats, workspace needs, support level, or measured
   usage only after reliable metering and tenant isolation exist.
6. Never charge for access to a user's own local Free Core data export.
7. Do not silently route a local task to a paid external model or hosted service.

## Entitlement and payment separation

The current backend supports an administrator-controlled allowlist through
`WORLDCORE_PREMIUM_FEATURES`. It is a development/operator control only. It is
not integrated with checkout, invoices, subscriptions, customer identity,
webhooks, signed licences, or automated renewals. It must not be populated from
client input.

Before commercial launch, implement:
- authenticated customer and organization identities;
- server-side payment-provider webhook verification and idempotency;
- a durable entitlement ledger with grant source, scope, start/end and audit trail;
- authorization checks at every Premium operation, not just in the UI;
- cancellation, refund, grace-period and dispute handling;
- tenant isolation, data deletion/export and privacy controls;
- usage metering and cost limits for hosted services;
- operational monitoring, backup/restore drills and support processes.

## Release gate

A feature can be sold only after its implementation is complete, server-side
authorization is tested, failure modes are documented, and the customer-facing
scope and service obligations are explicit. The Free Core must remain functional
without a payment account or remote licence service.
