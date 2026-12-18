# ETAPA 03 — WORLD AI WORKFORCE

## Purpose

Build a practical, governed workforce of specialized AI workers that can complete bounded user tasks, coordinate multi-step work, use only explicitly granted tools, and return traceable deliverables. This is a product layer above the existing provider-neutral AI orchestrator and task queue; it is not merely a chatbot and does not imply unrestricted autonomous access.

## Product promise

A user describes an outcome. WORLD AI WORKFORCE turns it into a structured work request, selects an appropriate specialist or team, proposes a plan, executes permitted steps, requests human approval for consequential actions, and returns a result with status, sources/evidence where applicable, and a record of what happened.

## Target users

- Individuals and families
- Students and educators
- Freelancers and independent professionals
- Tradespeople and small businesses
- Medium and large organizations
- Developers, agencies and service providers

## Core specialist roles

1. Personal Work Assistant — planning, organization, routine information work.
2. Research Analyst — research plans, source collection, evidence summaries.
3. Business Analyst — process analysis, KPI interpretation, operational recommendations.
4. Writer & Communications Specialist — drafts, editing, localization and structured documents.
5. Software Developer — code assistance, issue analysis, patches and documentation; no unreviewed deployment.
6. Marketing Specialist — campaign plans, content calendars, copy and performance analysis.
7. Sales & Customer Success Specialist — lead research, CRM preparation, response drafts and follow-up plans.
8. Customer Support Specialist — knowledge-grounded response drafts and case classification.
9. Operations Coordinator — checklists, schedules, workflow preparation and status tracking.
10. Education Tutor — explanations, practice plans, feedback and learning support.
11. Data Analyst — data validation, descriptive analysis and report generation.
12. Creative Product Specialist — briefs, product concepts, design specifications and production plans.

Role names are capabilities, not claims that every role is active or independently qualified. Regulated professional decisions remain subject to qualified human review.

## Functional architecture

- Workforce Registry: versioned worker profiles, capabilities, supported task types and status.
- Task Intake: validate objective, constraints, tenant, sensitivity and expected output.
- Planner: decompose a request into bounded steps and dependency graph.
- Team Composer: select one specialist or a coordinated team based on declared capabilities.
- Execution Coordinator: run steps through the existing AI Orchestrator and approved adapters.
- Tool Permission Gateway: deny by default; enforce user, organization, tenant, role and task-scoped grants.
- Human Approval Gate: pause before external side effects, financial actions, publication, deletion, sending messages, account changes or other consequential operations.
- Context & Memory Boundary: use only authorized task/user/organization context; isolate tenants and minimize retained data.
- Deliverable Builder: return documents, structured data, code patches, summaries or action proposals.
- Evidence & Provenance: record source references, model/provider, worker version, timestamps and execution trace.
- Cost & Usage Guard: explicit provider, budgets, timeouts, token/usage limits where supported, cancellation and no silent paid fallback.
- Audit & Observability: append-only events for planning, execution, denials, approvals, failures and completion.

## Execution lifecycle

```text
REQUESTED
  -> VALIDATING
  -> PLANNING
  -> AWAITING_APPROVAL (when required)
  -> QUEUED
  -> RUNNING
  -> REVIEW_REQUIRED (when output or action requires review)
  -> SUCCEEDED | FAILED | CANCELLED
```

Every transition must be validated and attributable. A failed or interrupted task must not be silently replayed if it could duplicate an external side effect.

## Autonomy and approval levels

- L0 — Recommend only; no tools or external actions.
- L1 — Read-only access to explicitly granted sources.
- L2 — Create drafts and proposed changes; user executes or approves.
- L3 — Execute approved, reversible actions within a narrow scope and budget.
- L4 — Multi-step delegated execution only for explicitly allowlisted workflows, with limits, audit and stop controls.

L4 is not unrestricted autonomy. No level bypasses legal requirements, tenant isolation, platform security or the approval gate. Financial transfers, purchases, legal submissions, publication, outbound communications, destructive operations and credential/security changes require explicit human approval unless a separately reviewed policy establishes a narrower safe exception.

## Security and privacy requirements

- No implicit provider selection and no paid-provider fallback.
- No tool is callable merely because a worker profile names it.
- Permission checks occur at execution time, not only at planning time.
- Tenant and organization context is mandatory for organization work.
- Secrets are never placed in prompts, logs or deliverables.
- Prompt injection and untrusted retrieved content must not change system policy or grant permissions.
- Enforce input/output size limits, timeouts, quotas, cancellation and bounded retries.
- Keep a durable audit trail without storing unnecessary sensitive payloads.
- Treat generated output as untrusted until validated and reviewed.
- Worker execution must not provide arbitrary shell, filesystem, network or deployment access by default.

## Integrations

- Existing AI Orchestrator and explicit provider registry.
- Existing durable task store and worker lifecycle.
- Account identity, organizations, membership roles and tenant boundaries.
- Kernel capability authorization and audit journal.
- PICO and Intelligence as permission-scoped data sources.
- Document, marketplace, business and commerce services through explicit adapters.
- WORLDCORE IDE and later mobile workspace.

A connector or integration remains unavailable until its adapter, permission model, user consent, error handling and operational limits are implemented.

## User experience

The workspace must show:
- available specialists and their actual activation status;
- what each worker can and cannot do;
- task objective, plan and estimated resource use where measurable;
- provider/model selection and any cost implications;
- progress, approvals required and cancellation control;
- final deliverable, provenance and execution history.

Planned capabilities must never be shown as active services.

## Implementation milestones

1. Workforce domain model and versioned worker registry.
2. Typed task request, plan, step graph and lifecycle contracts.
3. Team selection and bounded task decomposition.
4. Permission-aware execution adapter over the existing AI Orchestrator.
5. Human approval queue and action proposal model.
6. Durable persistence, cancellation, timeout, idempotency and recovery semantics.
7. Tenant-aware context and audit/provenance.
8. Cost/usage guardrails and explicit provider configuration.
9. API endpoints and integration with account/organization identity.
10. WORLDCORE IDE workforce workspace.
11. Specialist role packs and output templates.
12. Operational documentation and external acceptance checklist.

## Definition of implementation complete

Implementation is complete only when all planned code paths, persistence, authorization, error handling, API/UI integration, documentation and acceptance scenarios are present. Tests are then run separately outside GitHub as requested. Passing tests, security review and production readiness must not be claimed before evidence exists.

## External test plan (do not run in GitHub)

- Worker registry validation and versioning.
- Task decomposition, dependencies and invalid plans.
- Explicit provider routing and no-fallback behavior.
- Permission denial and permission revocation during execution.
- Human approval, rejection, expiry and replay protection.
- Cross-tenant isolation and organization role checks.
- Cancellation, timeout, crash recovery and duplicate prevention.
- Cost/usage limits and provider outage behavior.
- Prompt-injection resistance and untrusted-content handling.
- Audit completeness and sensitive-data minimization.
- UI accessibility, responsive layouts and task progress.
- End-to-end local-provider workflow using an explicitly configured local model.

## Current baseline

The repository already has a provider-neutral AI Orchestrator, explicit Ollama adapter, task persistence, an opt-in local worker CLI and kernel capability checks for API task execution. These are useful foundations, not a complete multi-agent workforce. The roadmap's 68% figure refers to the lower-level AI Orchestrator milestone, not completion of WORLD AI WORKFORCE.

## Operating constraints

- Work only on `worldcore-development`.
- Do not modify `main`.
- Preserve GitHub Free.
- Do not run or enable GitHub Actions.
- Do not run tests or builds in GitHub; testing is reserved for a separate local environment.


## Development implementation status — 2026-12-18

The first implementation increment adds:
- `worldcore/ai/workforce.py`: 12 built-in specialist profiles, bounded deterministic planning, SQLite work-request persistence, owner-scoped reads and approval decisions.
- `worldcore/app.py`: authenticated personal-workforce API for catalogue, planning, request history, approval/rejection and explicit-provider draft execution.
- `docs/ETAPA_03_WORLD_AI_WORKFORCE_ACCEPTANCE.md`: external acceptance checklist.

This is a partial implementation, not completion of the full stage. Execution currently performs one bounded AI generation call using the selected specialist roles and plan. Independent multi-agent step execution, tool adapters, organization workforce endpoints, a dedicated workforce UI, provider usage accounting/budgets, execution cancellation/timeouts, approval expiry and production-grade isolation remain open. No build or tests were run. Do not treat this increment as production-ready.


## Implementation increment 2 — sequential specialist workflow and workspace UI

Added to `worldcore/ai/workforce.py`:
- Specialist assignment for each of the four bounded plan steps.
- Atomic request claiming to prevent two concurrent run requests from executing the same work item.
- Explicit running, succeeded and failed state transitions.

Added to `worldcore/app.py`:
- Three sequential generation passes, each assigned to the specialist recorded in its plan step.
- Bounded previous-step context, bounded per-step output and bounded final result.
- Explicit provider/model selection and execution timeout.
- Audit events for request, success and failure.
- Consequential action categories remain blocked from execution even after approval until a dedicated tool adapter and policy controls exist.

Added to the frontend:
- `frontend/src/WorkforcePanel.tsx` provides specialist selection, explicit registered-provider selection, work request creation, request history, step assignment, status and result review.
- `frontend/src/api.ts` adds typed workforce API contracts.
- `frontend/src/App.tsx` integrates the panel into the workspace.
- `frontend/src/styles.css` styles responsive worker cards, workflow steps and result inspection.

## Remaining work before implementation freeze

- Independent agent contexts, structured inter-agent handoffs and parallelizable dependency graph.
- Tool adapter registry with deny-by-default permission scopes, consent, revocation and per-action approval.
- Organization/team and tenant-scoped workforce operations.
- Usage metering, cost budgets, quotas and per-user limits.
- Cancellation, deadlines, stale-running recovery and queue scheduling.
- Structured deliverables and evidence/provenance references.
- Better prompt-injection isolation and output validation.
- Production-grade security, accessibility and performance review.

This is still not production-certified. No build, unit, integration, browser or security tests have been run.


## Implementation increment 3 — cancellation and bounded operations

- Added authenticated request cancellation.
- Pending requests transition to `cancelled`; running requests transition to `cancel_requested` and stop cooperatively between provider calls.
- Added a cancellation control to the workforce workspace and visible cancellation states.
- Each provider call is bounded to 60 seconds; objective, per-step output, prior context and total output have explicit character caps.
- Cancellation does not forcibly interrupt a provider call already in progress. Token/cost metering, quotas and provider-side budget enforcement are still outstanding.
- Consequential actions remain blocked without a dedicated execution adapter, even after approval.

## Request quotas

- Workforce request intake currently enforces a limit of 30 new requests per user per UTC day and five simultaneously active requests per user.
- Task categories are allowlisted and validated before planning.
- These are protective application limits, not usage-based cost metering; provider token and monetary costs still require provider-side controls.

- Queue access performs conservative stale-run recovery: executions older than 15 minutes are marked failed, and stale cancellation requests are finalized as cancelled.
- Provider errors received after a cancellation request resolve to cancelled rather than leaving a stuck cancellation state.

- Each request persists the current specialist step; the UI displays progress and marks completed steps. Existing SQLite databases are migrated by adding the nullable-safe integer column with a default of zero.
