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

## Completion definition
An Issue is not complete because code was written or a branch exists. Completion requires: implementation, focused regression tests actually run, full relevant output, documentation, peer review, no unresolved critical finding, and coordinator acceptance. A test not run is NOT RUN, not PASS. A platform not tested is NOT VERIFIED.

## Execution reality
These instructions and shared files establish a collaboration protocol; they do not start autonomous agents. Agents must be launched by a real local runner or explicitly connected automation. No GitHub Actions are used.
