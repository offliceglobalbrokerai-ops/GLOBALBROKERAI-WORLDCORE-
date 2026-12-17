# WORLDCORE implementation roadmap

This roadmap describes planned work, not completed functionality.

## Milestone 0 — repository foundation
- [x] Establish project metadata and minimal FastAPI application
- [x] Add health endpoint and automated test
- [x] Add CI workflow and architecture notes
- [ ] Verify CI on GitHub

## Milestone 1 — kernel
- [x] Define module lifecycle and configuration contracts
- Add structured logging and error model
- [x] Add capability registry with explicit permissions
- [x] Add kernel unit and integration tests

## Milestone 2 — persistence and API
- Add repository interfaces
- Implement SQLite default storage and migrations
- Add optional PostgreSQL adapter
- Add authentication and authorization before exposing write APIs

## Milestone 3 — AI orchestration
- Define provider-neutral model interface
- Add optional Ollama adapter
- Require explicit provider selection
- Prohibit silent paid-provider fallback

## Milestone 4 — plugin engine
- Define plugin manifest and version contract
- Add permission declarations and isolation boundaries
- Add install, enable, disable, and health operations

## Milestone 5 — WORLDCORE IDE
- Build React + TypeScript interface
- Add API client and typed contracts
- Add local development workflow

## Milestone 6 — PICO intelligence
- Add explainable analytics interfaces
- Keep data provenance and confidence metadata
- Test deterministic behavior

## Milestone 7 — Termux and packaging
- Add idempotent Termux setup scripts
- Detect dependencies and architecture
- Never install paid services or enable remote services without consent

A milestone is complete only after implementation, tests, and documentation are verified.
