# Implementation Roadmap

**ID:** META-ROADMAP-001  
**Version:** 1.0.0  
**Status:** Proposed staged plan

## 1. Delivery strategy

Do not implement the full META catalogue at once. Deliver a secure vertical slice that proves a user can authenticate, enter an isolated workspace, submit a request, receive a bounded result and inspect an audit record.

Use the current repository as the starting point. Reuse existing kernel, auth, entitlement, plugin, worker, API and frontend code after reviewing its current behavior. Avoid parallel implementations.

## 2. Stage 0 — Baseline and reconciliation

Tasks:
- inventory current source files and public APIs;
- inspect the existing kernel and worker behavior;
- reconcile existing docs with the new META pack;
- identify duplicate responsibilities;
- establish a canonical component registry;
- identify CI workflows and prevent accidental paid or unnecessary runs;
- record known gaps and baseline test results.

Exit criteria:
- architecture owner identified;
- component list reconciled;
- no unreviewed duplicate core service;
- local test command documented;
- CI behavior and cost implications understood.

## 3. Stage 1 — Secure kernel foundation

Tasks:
- validate component registration and lifecycle;
- standardize capability declarations;
- ensure deny-by-default authorization;
- harden tenant-scoped persistence;
- define event envelope and idempotency rules;
- document worker threat boundary;
- add audit coverage for sensitive lifecycle actions.

Exit criteria:
- registration rejects invalid manifests;
- unauthorized capability use is denied;
- tenant isolation tests pass;
- lifecycle and audit behavior are tested;
- no claim of hostile-code sandboxing for in-process plugins.

## 4. Stage 2 — Identity, workspace and entitlement

Tasks:
- consolidate identity and organization membership;
- resolve trusted tenant/workspace context server-side;
- enforce authorization independently of entitlement;
- expose a minimal workspace and dashboard;
- provide Free plan defaults and quota visibility.

Exit criteria:
- cross-tenant tests pass;
- workspace switching does not leak data;
- expired entitlement behavior is deterministic;
- user can inspect account and usage state.

## 5. Stage 3 — Intelligence vertical slice

Tasks:
- define request/response contracts;
- implement intent classification and bounded planning;
- route only registered capabilities;
- add provider policy and local model adapter;
- validate outputs before side effects;
- expose partial completion and approval-required states.

Exit criteria:
- one end-to-end task works locally;
- model failure has bounded fallback;
- resource/cost limits are enforced;
- every execution has correlation and audit references.

## 6. Stage 4 — Knowledge and analysis

Tasks:
- implement source records and provenance;
- distinguish verified, supported, unverified, conflicting and generated content;
- add freshness tracking;
- build one useful comparison/report workflow.

Exit criteria:
- every sourced claim has provenance;
- conflicts and uncertainty are visible;
- generated content is not misrepresented as verified evidence.

## 7. Stage 5 — First product domain

Select one domain based on user validation and implementation readiness. Recommended candidate: a focused opportunity-to-project workflow, because it exercises discovery, analysis, trust, tasks and documents without requiring a full payment marketplace.

Deliver:
- one discovery source;
- one validated result type;
- user-approved conversion into a project;
- progress and outcome tracking.

Exit criteria:
- a real user can complete the workflow;
- source freshness is visible;
- user approval is recorded;
- no external commitment is made automatically.

## 8. Stage 6 — Monetization pilot

Tasks:
- define product/plan/entitlement data model;
- enforce entitlements server-side;
- meter one costly capability;
- provide transparent quota and upgrade messaging;
- test subscription expiration and payment failure states.

Exit criteria:
- no unauthorized paid capability access;
- no hidden usage charge;
- ledger and usage reconciliation are testable;
- Free user data remains available.

## 9. Stage 7 — Expand domains

Prioritize Marketplace, Learning, Communication, Research and Career according to demand, data availability, legal review and operating cost. Each domain must ship as a vertical slice with contracts, tests, monitoring and owner.

## 10. Stage 8 — Production readiness

Required:
- security and privacy review;
- dependency and license review;
- backup restore exercise;
- incident response and escalation;
- monitoring and alerting;
- capacity and cost budgets;
- deployment and rollback runbooks;
- support ownership;
- accessibility and localization checks;
- documented service objectives based on actual capacity.

## 11. Parallel work streams

Parallelize only where contracts are stable:
- architecture/registry and API contracts;
- identity/tenant isolation and frontend workspace;
- local AI provider adapter and intelligence request model;
- knowledge provenance and domain discovery adapters;
- test harness and documentation.

Do not parallelize multiple teams against changing shared schemas without a contract owner.

## 12. Quality gates

A work item is complete only when:
- acceptance criteria are explicit;
- code is reviewed;
- relevant tests are run and results recorded;
- security and tenant impact are assessed;
- documentation is updated;
- migration/rollback is addressed;
- lifecycle state is advanced with evidence.

## 13. Cost and GitHub policy

Prefer local tests and local model execution during early development. Do not add a workflow, hosted runner, paid API, cloud database or external SaaS dependency without explicit approval and a cost estimate. Documentation commits should use `[skip ci]` where supported to avoid unnecessary CI execution.

## 14. Current baseline

This roadmap is a proposal. It does not claim that any stage above has been completed. Existing repository code is a starting point and must be revalidated against current tests and security criteria.
