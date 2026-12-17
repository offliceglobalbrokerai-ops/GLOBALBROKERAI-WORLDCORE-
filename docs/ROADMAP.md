# WORLDCORE implementation roadmap

Percentages below are engineering estimates from the code currently present in the repository. They are not test-pass rates, production-readiness claims, or proof of deployment.

## Current progress

| Area | Estimated implementation | Evidence / remaining work |
|---|---:|---|
| Repository foundation and architecture | 85% | FastAPI package, metadata, CI definition and architecture docs exist; CI execution still needs verification. |
| WORLDCORE Kernel | 55% | In-memory module registry, deny-by-default capability policy and synchronous event bus exist; logging, error model, lifecycle integration and hardening remain. |
| AI Orchestrator | 45% | Provider contract, explicit routing and Ollama HTTP adapter exist; execution queue, cancellation, streaming, retries and end-to-end Ollama tests remain. |
| Database and API | 40% | SQLite task persistence and create/list/read endpoints exist; migrations, authentication, authorization, task execution and optional PostgreSQL remain. |
| Plugin Engine | 5% | Kernel primitives can support it; manifest, lifecycle integration, isolation and install operations are not implemented. |
| WORLDCORE IDE | 0% | React/TypeScript application not implemented. |
| PICO Intelligence | 0% | Analytics layer not implemented. |
| Termux installer and packaging | 0% | Installer and device setup not implemented. |
| Deployment and operations | 0% | No production deployment, monitoring or backup workflow verified. |

**Overall project estimate: approximately 20%.** This is a rough weighted planning estimate across the platform, not a measured completion metric. UI, installer, plugin engine and production operations are still missing.

## Milestone 0 — repository foundation
- [x] Establish project metadata and minimal FastAPI application
- [x] Add health endpoint and automated test
- [x] Add CI workflow and architecture notes
- [ ] Verify CI on GitHub

## Milestone 1 — kernel
- [x] Define module lifecycle and configuration contracts
- [ ] Add structured logging and error model
- [x] Add capability policy with explicit permissions
- [x] Add kernel unit tests
- [ ] Verify all tests in CI

## Milestone 2 — persistence and API
- [x] Implement local SQLite task storage
- [x] Add task create, list and read endpoints
- [ ] Add schema migrations
- [ ] Add authentication and authorization before network exposure
- [ ] Add optional PostgreSQL adapter
- [ ] Add task execution and lifecycle transitions

## Milestone 3 — AI orchestration
- [x] Define provider-neutral model interface
- [x] Add optional Ollama adapter
- [x] Require explicit provider selection
- [x] Prohibit silent paid-provider fallback
- [ ] Add execution queue, cancellation and streaming
- [ ] Add end-to-end tests against a local Ollama instance

## Milestone 4 — plugin engine
- [ ] Define plugin manifest and version contract
- [ ] Add permission declarations and isolation boundaries
- [ ] Add install, enable, disable and health operations

## Milestone 5 — WORLDCORE IDE
- [ ] Build React + TypeScript interface
- [ ] Add API client and typed contracts
- [ ] Add local development workflow

## Milestone 6 — PICO intelligence
- [ ] Add explainable analytics interfaces
- [ ] Keep data provenance and confidence metadata
- [ ] Test deterministic behavior

## Milestone 7 — Termux and packaging
- [ ] Add idempotent Termux setup scripts
- [ ] Detect dependencies and architecture
- [ ] Never install paid services or enable remote services without consent

A milestone is complete only after implementation, tests, and documentation are verified. Local SQLite is the default; no paid API or hosted runtime is required.
