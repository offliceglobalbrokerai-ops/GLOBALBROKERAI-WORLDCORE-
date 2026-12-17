# Free Core and Monetization Architecture

**ID:** META-BILLING-001  
**Version:** 1.0.0  
**Status:** Proposed commercial model

## 1. Product principles

The Free tier must remain a useful, honest entry point. Paid tiers add capacity, collaboration, advanced capabilities or service guarantees; they must not rely on dark patterns or hidden charges.

Possible product tiers are hypotheses, not approved prices:
- Free;
- Plus;
- Professional;
- Team;
- Enterprise;
- All Access.

Prices previously discussed in chat are not validated market prices and must not be embedded as production configuration.

## 2. Separation of concerns

Keep these concepts distinct:

1. Product — what is offered.
2. Plan — commercial package.
3. Subscription — purchased agreement and billing period.
4. Entitlement — capabilities granted to a subject.
5. Usage allowance — measurable quota.
6. Metered usage — actual consumption.
7. Invoice/payment — financial settlement record.
8. Authorization — permission to access a resource.

A subscription does not directly authorize arbitrary resource access. The server evaluates authorization and entitlement independently.

## 3. Entitlement record

```json
{
  "entitlement_id": "opaque-id",
  "subject_id": "opaque-id",
  "tenant_id": "opaque-id",
  "product_id": "professional",
  "capabilities": ["advanced_analysis", "project_automation"],
  "limits": {
    "monthly_ai_credits": 1000,
    "active_projects": 20
  },
  "valid_from": "2026-01-01T00:00:00Z",
  "valid_until": null,
  "status": "ACTIVE",
  "version": 1
}
```

The example is illustrative. Entitlement evaluation must be server-side and auditable.

## 4. Free core baseline

Candidate Free capabilities:
- account and basic workspace;
- core dashboard and navigation;
- limited universal search;
- basic project/task management;
- access to selected knowledge and creation features;
- limited AI usage with transparent quotas;
- basic data export and account controls;
- access to public marketplace discovery.

The exact Free boundary requires cost modeling and user validation. Do not remove access to user-owned data merely because a plan expires.

## 5. Monetization channels

- subscription plans;
- usage-based AI credits;
- marketplace commissions;
- API usage plans;
- enterprise agreements;
- white-label licensing;
- paid domain modules;
- professional integrations;
- optional research and analytics services.

Every fee, tax, commission and third-party cost must be disclosed before commitment.

## 6. Usage metering

Record:
- tenant and subject;
- capability and operation;
- provider/model where relevant;
- quantity and unit;
- timestamp and correlation ID;
- estimated and actual internal cost where available;
- billable classification;
- idempotency reference.

Do not trust client-reported usage. Meter on the server or reconcile against provider usage data.

## 7. AI provider cost control

Route to local or external providers based on:
- data classification and policy;
- capability/quality requirement;
- cost budget;
- latency and availability;
- user/tenant configuration.

Local inference is not cost-free: measure compute, memory, energy and support costs. External providers are optional and require explicit configuration, secrets management and cost ceilings.

## 8. Billing integrity

Financial amounts use decimal-safe representation and explicit currency. Never use binary floating-point for ledger amounts. Ledger history is append-only; corrections are compensating entries. Payment webhooks require signature verification and replay protection. Reconciliation must compare internal records with provider settlement records.

## 9. Free-tier protection

- no automatic paid conversion without valid consent;
- visible quota and reset information;
- warning before paid usage or quota exhaustion;
- no hidden overage;
- preserve user export and deletion rights;
- degrade optional features gracefully;
- do not silently send restricted data to external models;
- keep a local/degraded fallback where technically feasible.

## 10. Commercial validation

Before publishing prices:
- estimate infrastructure and support costs;
- test willingness to pay;
- compare alternatives and market segments;
- define gross-margin targets;
- define refund/cancellation terms;
- assess tax, consumer and payment obligations;
- validate marketplace commission economics.

No revenue or valuation claim should be based solely on this proposal.
