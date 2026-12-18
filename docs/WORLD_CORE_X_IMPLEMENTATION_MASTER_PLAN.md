# WORLD CORE X — Implementation Master Plan

Date: 2026-12-18
Status: sequenced delivery plan; percentages are not claimed by this document.
Target branch: `worldcore-development`

## 1. Delivery objective

Deliver one integrated, local-first global platform by extending the existing repository. The immediate objective is not to implement 50 independent modules in parallel. It is to secure and consolidate the shared foundations, then deliver vertical capabilities on stable contracts.

Preserve React/TypeScript/Vite, FastAPI, SQLite default, optional PostgreSQL and permanent Free Core. No mandatory paid AI API, hosted service or billing dependency may be introduced into Free Core.

## 2. Current baseline from repository documentation

The repository documents:
- Kernel lifecycle, capability policy, persistent metadata, diagnostics and hash-linked local audit.
- Account registration/login/session handling and organization membership APIs.
- Selected tenant-scoped task, PICO, intelligence and organization plugin catalogue/package APIs.
- AI provider interface and local Ollama adapter with explicit provider choice.
- Plugin metadata/package handling and an external supervisor contract.
- Product catalogue and separate feature grant/readiness state.
- Versioned jurisdiction registry and rule governance.
- React/TypeScript/Vite frontend and local Termux launcher.

The repository also documents material gaps:
- No verified OS-level plugin sandbox enforcement.
- MFA is specified but not implemented.
- Tenant isolation is partial; legacy/global endpoints and some domains remain unscoped.
- PostgreSQL production adapter and formal migration strategy remain incomplete.
- Payment provider integration, customer subscription lifecycle, ledger reconciliation and paid entitlements remain incomplete.
- Several workforce/agent capabilities remain sequential or metadata-only rather than independently autonomous.
- No verified production deployment, monitoring, backup/restore or regional operations evidence.

This baseline is derived from repository documentation. It must be reconciled with source inventory and later test evidence.

## 3. Implementation phases and exit gates

### Phase 0 — Repository and architecture control (P0)
Deliver:
- Inventory routes, tables, database files, migrations, background workers, plugins, frontend pages and secrets/configuration.
- Map each existing entity to the canonical data model.
- Map routes to authentication, authorization and tenant scope.
- Identify duplicate tables and legacy global interfaces.
- Establish status vocabulary and module ownership.

Exit gate: reviewed inventory and gap register; no code path assumed safe solely because it exists.

### Phase 1 — Kernel runtime and execution safety (P0)
Deliver:
- Complete static review of kernel lifecycle and execution gateway.
- Validate lifecycle concurrency and persistence boundaries.
- Define external sandbox supervisor protocol and deployment contract.
- Require OS-level filesystem/network/syscall/resource restrictions before plugin execution.
- Add safe cancellation, timeout, restart recovery and execution audit.
- Keep plugin code inert until the sandbox is independently validated.

Exit gate: adversarial tests and independent review evidence for the configured sandbox; no in-process plugin execution.

### Phase 2 — Identity, MFA and authorization (P0)
Deliver:
- Complete MFA enrollment, challenge, recovery and revocation.
- Review account recovery, email verification, session rotation and rate limiting.
- Bind every organization membership to authenticated principals.
- Centralize deny-by-default permission checks.
- Define support/admin access and privileged-operation approval.
- Build a complete route authorization matrix.

Exit gate: positive and negative authorization tests for personal, organization, admin and service principals.

### Phase 3 — Tenant isolation and canonical data/migrations (P0)
Deliver:
- Inventory every tenant-owned table, file, cache, event, export and background job.
- Add explicit owner/tenant scope where missing.
- Keep legacy unassigned records unassigned pending review.
- Create additive versioned migration framework.
- Add backup/restore and interrupted migration handling.
- Enforce tenant scope in all read/write paths.

Exit gate: cross-tenant negative tests across APIs, jobs, files, analytics, search, exports and audit views.

### Phase 4 — AI Workforce and tool orchestration (P1)
Deliver:
- Canonical worker/task/step/run/approval/output contracts.
- Independent worker context boundaries and delegation.
- Tool registry with permission declarations and runtime re-checks.
- Prompt injection isolation and provenance.
- Cost/token metering and budget enforcement.
- Structured deliverables and evidence references.
- Safe cancellation, retries, quotas and operator visibility.

Exit gate: repeatable workflows, explicit user approvals, no unauthorized external side effects, measurable usage and full audit.

### Phase 5 — Business, marketplace and digital products (P1)
Deliver:
- Business workspace templates and task workflows.
- Marketplace listing lifecycle and publisher trust.
- Product readiness and saleability controls.
- Opportunity matching with explainable evidence.
- Digital asset/IP ownership and license records.
- Customer support and onboarding workflows.

Exit gate: every displayed product is accurately marked available, beta, planned or retired; no planned service can be purchased.

### Phase 6 — Commerce and payments (P1/P2)
Deliver:
- Customer commercial profiles and regional price books.
- Provider-neutral payment adapter.
- Signed webhook verification and replay protection.
- Idempotent orders, refunds, disputes and payouts.
- Ledger and reconciliation.
- Usage metering and cost visibility.
- Entitlement lifecycle tied to verified payment state and implementation readiness.

Exit gate: provider sandbox tests, reconciliation, refund/dispute tests, finance/legal review. Free Core remains unaffected by all payment failures.

### Phase 7 — Globalization, jurisdiction and localization (P2)
Deliver:
- Locale/language/currency preferences.
- Evidence-backed country/subnational jurisdiction packs.
- Two-person review for high-impact rules.
- Data residency and transfer policy.
- Regional availability and provider eligibility.
- Localized customer-facing notices and support.

Exit gate: each enabled market has named owner, current evidence, qualified review and acceptance records. Unknown markets remain unavailable for regulated/commercial capabilities.

### Phase 8 — Operations, scale and launch (P2/P3)
Deliver:
- Structured logs, metrics, traces and SLOs.
- Backup/restore and disaster recovery.
- Incident response and support escalation.
- Regional deployment cells and controlled failover.
- Load, performance and penetration testing.
- Accessibility review and customer feedback loops.
- Staged pilot and launch readiness.

Exit gate: measured capacity, operational ownership, incident exercises, recovery evidence and independent security assessment.

## 4. Dependency order

```text
Repository inventory
  -> Kernel and execution safety
  -> Identity, MFA and authorization
  -> Tenant isolation and migrations
  -> AI Workforce and tools
  -> Business and marketplace
  -> Commerce and payments
  -> Jurisdiction and localization
  -> Operations, scale and launch
```

Some documentation, UI design and non-sensitive local prototypes can proceed in parallel, but production activation must respect these dependencies.

## 5. First sellable scope

Do not try to sell the entire ecosystem before the first product is real. Select one narrow product only after:
- exact customer and problem are defined;
- feature is implemented, secured and supportable;
- price, delivery scope and cancellation are clear;
- customer data handling and jurisdiction are reviewed;
- billing and entitlement state are verified;
- support and refund process exist.

The current catalogue marks most Premium offerings as planned. Do not market them as live.

## 6. Progress reporting

Report each domain separately:
- specification completeness;
- source implementation;
- integration status;
- tests executed and pass/fail;
- security review;
- acceptance evidence;
- production status.

Never average a documentation percentage into implementation completion. Never mark a test passed unless it was actually executed in a recorded environment.

## 7. Operating constraints

- Work only on `worldcore-development`.
- Never modify `main` as part of this work.
- Preserve GitHub Free.
- Do not run GitHub Actions.
- Do not run builds or tests until the user authorizes the separate test phase.
- Do not add mandatory paid services or cloud dependencies.
- Keep all claims traceable to repository evidence.

## 8. Immediate next engineering block

1. Reconfirm current branch head and repository tree.
2. Inventory Kernel Runtime and execution supervisor source.
3. Perform static review without running tests/build.
4. Record concrete gaps and affected files.
5. Implement the highest-priority safe corrections.
6. Then proceed to Identity/MFA/Permission Engine.
