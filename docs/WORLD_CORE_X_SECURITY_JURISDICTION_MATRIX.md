# WORLD CORE X — Security and Jurisdiction Control Matrix

Date: 2026-12-18
Status: control requirements and release gates; not a legal certification or security audit.
Target branch: `worldcore-development`

## 1. Policy model

Security controls apply globally. Jurisdiction rules add region-specific requirements; they do not weaken baseline platform security. Resolve policy using authenticated principal, tenant, service, data classification, processing location and current jurisdiction evidence.

Unknown, missing, expired, overdue or unreviewed commercial/regulatory rules must not be interpreted as permission. Fail closed for the affected regulated or commercial capability, while preserving the permanently free local-first Free Core.

## 2. Control matrix

| Domain | Baseline control | Jurisdiction-dependent control | Required evidence before activation |
|---|---|---|---|
| Identity and accounts | secure password/session handling, revocation, rate limits | identity assurance, recovery and age-related rules where applicable | threat model, MFA/recovery tests, local legal review |
| Organizations | verified membership, least privilege, last-owner invariant | legal-entity verification and representative authority | membership negative tests, verification source and review |
| Tenant data | server-side tenant scope on every boundary | residency, cross-border transfer, retention and deletion | cross-tenant denial tests, data-flow map, transfer review |
| AI processing | explicit provider, no silent paid fallback, user approval for consequential actions | automated decision, transparency, data transfer and sector restrictions | provider data terms, prompt/data handling review, human oversight |
| Plugins/connectors | untrusted input, explicit grants, no in-process execution | local hosting, data transfer, sector/vendor restrictions | sandbox threat model, permission review, signature and isolation tests |
| Commerce/payments | provider tokenization, idempotency, ledger reconciliation | payment-provider eligibility, tax, consumer rights, invoicing, sanctions | provider approval, webhook tests, finance/legal review |
| Documents/contracts | access controls, versions, retention, audit | e-signature validity, consumer and contract rules | provider evidence, jurisdiction-specific legal review |
| Health/wellbeing | restricted data classification, minimization, consent and access logging | health data rules, medical device/clinical claims and local provider rules | privacy impact review, qualified clinical/legal review |
| Marketing/customer data | purpose limitation, opt-out and access controls | consent, marketing, cookies and profiling rules | consent evidence, suppression tests, legal review |
| Accessibility | accessible interaction and content | local statutory accessibility requirements | WCAG review and local accessibility assessment |
| Tax/business services | clear informational boundary; no unsupported professional advice | tax registration, invoicing and regulated professional requirements | qualified local review and current evidence |
| Security operations | incident response, vulnerability management, protected audit | breach notification and regulator deadlines | tabletop exercise, contact/escalation evidence |
| Data deletion/export | authenticated export and deletion workflows | statutory retention, legal holds and response deadlines | lifecycle test, retention schedule and legal sign-off |

## 3. Jurisdiction record requirements

Each jurisdiction pack/rule must include:
- country code and optional subnational code;
- stable rule identifier, type and monotonically increasing version;
- status: unverified, reviewed, active or retired;
- effective_from and effective_until where relevant;
- source reference, source publisher and evidence date;
- accountable owner and qualified reviewer;
- reviewed_at and review_due_at;
- decision and machine-readable parameters;
- test cases and known limitations;
- data residency/transfer and retention notes where relevant.

Rule versions are immutable. Changes create a new version. Two-person approval is required for activation of high-impact rule changes. Approval is not proof of legal compliance.

## 4. Decision semantics

Use explicit outcomes:
- allowed: reviewed, current rule permits the requested capability.
- denied: reviewed rule prohibits the capability.
- manual_review_required: missing, ambiguous, expired, overdue or conflicting evidence.
- not_configured: required provider or regional capability is not configured.
- unavailable: capability is not offered in that region.

Never collapse these outcomes into a single boolean or infer availability from country code, currency, locale or user-selected country.

## 5. User-selected location versus legal jurisdiction

A country chosen in onboarding is a preference for language, display and initial experience. It does not prove residence, citizenship, tax residence, business registration, physical location or legal eligibility. Where a regulated service needs verified location or entity status, use a lawful verification process and retain only necessary evidence.

## 6. Free Core protection

- Free Core must remain available without payment or remote entitlement checks.
- Unknown jurisdiction data must not disable local-first Free Core.
- Commercial restrictions apply only to the affected commercial/regulated feature.
- Premium cancellation cannot lock Free Core data.
- No silent migration of local data to a remote region/provider.
- Export remains available subject to legitimate legal retention and security constraints.

## 7. Security baseline and identity

- Passwords are salted and hashed using an appropriate password hashing function.
- Session tokens are random, stored as fingerprints and revocable.
- MFA and secure recovery are required before broad production launch.
- Admin actions use least privilege and stronger authentication.
- Service credentials are scoped, rotated and revocable.
- Secrets are supplied through protected configuration/secret management, never committed.
- Authentication does not imply authorization.
- Every tenant resource access checks server-derived ownership and membership.
- Support access is time-limited, scoped and audited.

## 8. Financial and commerce controls

- No raw card data or CVV storage.
- Verify provider webhook signatures and replay protections.
- Persist idempotency and provider event identifiers.
- Reconcile payment, refund, dispute, payout and entitlement state.
- A browser redirect is not proof of payment.
- An operator grant is not a paid subscription.
- A paid entitlement is not proof the feature is implemented.
- Preserve auditable ledger entries and financial retention requirements.

## 9. AI, agent and tool controls

- Provider/model selection is explicit.
- No silent paid provider fallback.
- Show expected or actual usage/cost where available.
- Approval is scoped to a specific action and context.
- Re-check permission at execution time.
- Treat retrieved content, documents and tool output as untrusted.
- Prevent prompt injection from overriding system policy or user authorization.
- Require human confirmation for money movement, legal commitments, external communication and destructive actions.
- Do not enable autonomous external side effects until connector permissions, sandbox, audit and cancellation are verified.

## 10. Security incident and evidence management

Every incident record includes severity, affected service/tenant, discovery time, containment, impact assessment, evidence references, decisions, notifications, recovery and post-incident actions. Access to incident evidence is restricted. Do not put secrets or unnecessary personal data into incident titles or general logs.

## 11. Current registry boundary

The repository has versioned jurisdiction metadata and rule governance foundations. Existing documentation states that the registry is not globally complete and does not certify legal compliance. Seeded ISO country records are reference metadata, not approved market availability. No country may be marked legally cleared merely because it appears in the catalogue.

## 12. Activation gate

A country/service combination may be activated only when:
1. the relevant rule pack is current and evidence-backed;
2. qualified local review is recorded where required;
3. payment/provider and tax capabilities are independently configured where relevant;
4. privacy, residency and transfer requirements are assessed;
5. the service itself is implemented and security reviewed;
6. acceptance evidence exists;
7. a named owner and next review date are assigned.

This matrix is an engineering control framework, not legal advice. Qualified counsel and specialists must review applicable requirements before launch.
