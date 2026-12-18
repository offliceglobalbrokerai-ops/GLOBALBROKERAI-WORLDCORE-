# Product Module Acceptance Matrix

Date: 2026-12-18
Branch: `worldcore-development`

This matrix defines minimum acceptance evidence. It does not imply that a module currently passes.

| Product | First usable release | Required tests | Monetization gate |
|---|---|---|---|
| PICO Intelligence | Saved deterministic analyses with provenance | Input validation, tenant isolation, repeatability, export | Paid tier only after distinct premium limits/features work server-side |
| AI Workforce | User-triggered tasks with execution history | Permission-at-execution, provider pinning, cancellation, timeout, cost visibility | Charge only measured usage or a clearly defined subscription allowance |
| WORLD Marketplace | Searchable reviewed catalogue | Publisher revocation, package hash, manifest validation, safe rendering, lifecycle | No checkout until payment and entitlement reconciliation are real |
| WORLD Opportunity | Saved opportunities and explainable matching | Eligibility rules, expiry, authorization, provenance | Paid research/monitoring only with measurable ongoing value |
| Business Builder | Business workspace and reusable templates | Ownership, export, draft warnings, locale handling | Subscription only after recurring workflow value is demonstrated |
| Developer Hub | API reference and manifest validator | Schema compatibility, examples, auth, rate limits | Paid API limits only after metering and billing are verified |
| WORLD Education | Learning paths and progress | Content attribution, assessment, accessibility, progress persistence | Paid courses only with defined content and refund/support terms |
| Enterprise | Organization administration and audit export | Tenant isolation, role escalation, audit completeness | Contract only after security, support, SLA and data terms are deliverable |
| Global layer | Locale/currency preferences and jurisdiction registry | Unknown-country behavior, versioning, localization fallback | Regional add-ons only where local requirements and support are actually met |

## Release checklist

A module is not releasable until all applicable items are complete:
- [ ] Product owner and target customer defined.
- [ ] Free Core boundary documented.
- [ ] API and data contracts reviewed.
- [ ] Authorization enforced server-side.
- [ ] Tenant boundaries tested.
- [ ] Data retention and deletion behavior documented.
- [ ] Error handling and recovery documented.
- [ ] Security review completed.
- [ ] Unit and API tests executed successfully.
- [ ] Integration and regression tests executed successfully.
- [ ] Accessibility and responsive UI checked where applicable.
- [ ] Pricing, terms, support and refund policy reviewed.
- [ ] Telemetry and operational ownership established.
- [ ] Rollback plan available.

## Revenue definitions

Keep these metrics separate:
- GMV: total value transacted through a marketplace.
- Gross platform revenue: fees, subscriptions and service revenue recognized by the platform.
- Cash collected: payments successfully received, net of refunds and chargebacks.
- Contribution margin: revenue less variable delivery, payment, support and infrastructure costs.
- Profit: revenue less all applicable operating costs, taxes and other expenses.

A forecast is not a sale. A signed contract is not cash collected. Marketplace GMV is not platform revenue.
