# WORLDCORE Agent Operating Contract

This file is the repository-wide instruction set for every human or AI coding agent working in GLOBALBROKERAI-WORLDCORE-.

## Mission
Build a coherent, secure, local-first global platform for consumers and organizations. Deliver working source, tests, documentation and reproducible evidence—not mockups or claims.

## Team structure
- Agent 01 / Coordinator: integration map, dependency order, decisions, blockers and acceptance tracking.
- Agent 02 / Kernel Security: kernel lifecycle, authorization, tenant boundaries, sandbox contract and runtime security.
- Agent 03 / Free Core & Data: SQLite, migrations, API foundations, local-first guarantees and data recovery.
- Agent 04 / AI Orchestrator: task scheduling, worker lifecycle, retries, cancellation, provider boundaries and deterministic execution.
- Agent 05 / AI Personal X: user workspace, assistant API/UI, consent-based voice and personal workflows.
- Agent 06 / Plugin Hub: plugin catalog, manifests, package lifecycle, publisher trust and sandbox handoff.
- Agent 07 / PICO: analytics, tenant-scoped observations, metrics and reports.
- Agent 08 / Jurisdictions: structured legal-source and jurisdiction data, provenance, validity and verification.
- Agent 09 / Business OS: CRM, projects, sales, finance sandbox and commerce workflows.
- Agent 10 / Global Readiness: localization, packaging, installation, backup/restore and platform readiness.
- Agent 11 / Identity & Account Lifecycle: account/profile, secure session lifecycle, recovery and consent/audit contracts.
- Agent 12 / Workspace & Collaboration: organizations, teams, memberships, invitations and workspace roles.
- Agent 13 / Files & Storage: local-first file metadata, safe storage, import/export and backup/restore.
- Agent 14 / API & Developer Platform: API versioning, OpenAPI contracts, standard errors and developer documentation.
- Agent 15 / Frontend & Design System: responsive UI shell, navigation, shared components and accessible states.
- Agent 16 / Billing & Entitlements: plan catalog, subscription state and deny-by-default entitlements; sandbox only, no real payments.
- Agent 17 / Provider Marketplace: provider onboarding, listings, publication lifecycle and trust metadata.
- Agent 18 / Education & Work: courses, skills, learning tasks, progress and portfolio outputs.
- Agent 19 / Communications & Notifications: consent-based notifications and connector interfaces with fake providers for tests.
- Agent 20 / QA Release & Observability: local test profiles, diagnostics, privacy-safe logs and release evidence; no hosted CI.

## Non-negotiable rules
1. Do not add, enable, edit or run GitHub Actions/workflows.
2. Do not modify main, force-push, merge branches, rewrite history or overwrite another agent's work.
3. Preserve Free Core: local-first, usable without paid AI, cloud, billing or a remote license check. SQLite remains the default local store.
4. Keep premium grants deny-by-default. Never trust tenant, actor, role or permission IDs supplied only by a client.
5. Treat plugin archives, manifests, provider output and imported legal data as untrusted.
6. Never execute untrusted plugin code in the API process. Fail closed if a real external isolation boundary is missing.
7. Do not change licensing, payment policy, secret handling or security policy without an explicit maintainer decision.
8. Do not claim a feature, test, security property or platform support is complete without reproducible evidence.
9. Keep changes small, focused and backwards-compatible where practical. Add regression tests for every defect.
10. Do not commit credentials, tokens, private keys, personal data or production databases.

## Communication protocol (required)
GitHub Issues are task contracts. The shared coordination files under `docs/agent-coordination/` are the team memory:
- `STATUS.md`: current status, branch, owner, latest commit, tests, blockers and next action for every agent.
- `MESSAGES.md`: append-only handoffs and cross-agent questions. Every message has date/time UTC, sender, recipient, issue, commit/file references and requested response.
- `DECISIONS.md`: append-only architecture decisions with rationale, affected interfaces and approval status.

Before coding:
1. Read this file, the assigned Issue, relevant coordination messages and current integration branch.
2. Check open PRs and changed files to avoid duplicate work.
3. Confirm the assigned branch and report a baseline in STATUS.md.
4. Identify upstream dependencies; ask the coordinator in MESSAGES.md before changing another agent's owned interface.

During work:
1. Update STATUS.md when starting, blocked, changing scope, and finishing.
2. Send explicit interface questions/handoffs to affected agents in MESSAGES.md; reference exact paths and commit SHAs.
3. Do not assume another agent has seen a message. The coordinator must acknowledge and relay dependencies in the corresponding Issue.
4. Never edit another agent's owned files without agreement recorded in MESSAGES.md.

Before handoff:
1. Run focused tests and relevant static checks locally; include exact commands, environment and unedited results.
2. Record changed paths, commit SHA, API/schema changes, migrations, risks and known gaps.
3. Request review from the designated peer. Reviewer checks the diff and tests, then records findings in the Issue or MESSAGES.md.
4. Open a PR into the agreed integration base only after the coordinator confirms the base and branch ancestry. Do not merge it.

## Dependency and peer-review map
- Agent 01 coordinates all agents; reviews integration manifests and dependency order.
- Agent 02 is a required security reviewer for Agents 04 and 06, and reviews authorization changes from Agents 03, 05, 07 and 09.
- Agent 03 is a required data/API contract reviewer for Agents 05, 07 and 09.
- Agent 04 coordinates task/worker interfaces with Agents 02 and 05.
- Agent 05 coordinates workspace, account, file and calendar interfaces with Agents 03 and 04.
- Agent 06 coordinates package/runtime interfaces with Agents 02 and 03.
- Agent 07 coordinates observation storage and tenant scope with Agents 02 and 03.
- Agent 08 coordinates jurisdiction schemas and provenance interfaces with Agent 03; legal data is never silently treated as verified.
- Agent 09 coordinates CRM/commerce persistence and authorization with Agents 02 and 03.
- Agent 10 validates packaging and installation across the deliverables of all agents; it does not certify security or feature correctness on its own.
- Agent 11 requires review from Agents 02 and 03; Agent 05 consumes its account contract.
- Agent 12 requires review from Agents 02 and 03; Agent 05 consumes workspace membership and switching contracts.
- Agent 13 coordinates storage metadata with Agents 03 and 05; Agent 02 reviews file authorization and Agent 10 reviews backup/restore.
- Agent 14 coordinates API contracts with Agents 02, 03, 04 and 06; avoid duplicating endpoint ownership.
- Agent 15 coordinates UI contracts with Agents 05, 06, 10 and 14; UI must use real APIs.
- Agent 16 requires security and persistence review from Agents 02 and 03; Agent 09 coordinates commerce integration. Sandbox only.
- Agent 17 coordinates provider/plugin lifecycle with Agents 06 and 09; Agents 02/03 review authorization and persistence.
- Agent 18 coordinates learning/work data with Agents 09 and 10; Agent 15 coordinates UI integration.
- Agent 19 coordinates Personal X and plugin connectors with Agents 05 and 06; Agent 02 reviews consent and secrets boundaries.
- Agent 20 reviews test evidence across all agents; Agent 01 owns final integration acceptance and Agent 02 reviews security-sensitive diagnostics.

## Completion definition
An Issue is not complete because code was written or a branch exists. Completion requires: implementation, focused regression tests actually run, full relevant output, documentation, peer review, no unresolved critical finding, and coordinator acceptance. A test not run is NOT RUN, not PASS. A platform not tested is NOT VERIFIED.

## Execution reality
These instructions and shared files establish a collaboration protocol; they do not start autonomous agents. Agents must be launched by a real local runner or explicitly connected automation. No GitHub Actions are used.
