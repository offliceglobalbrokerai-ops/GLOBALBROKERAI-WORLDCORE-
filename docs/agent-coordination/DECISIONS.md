# Agent Architecture Decisions

Append decisions with status PROPOSED / ACCEPTED / REJECTED. Only an explicit maintainer decision or coordinator approval within the agreed authority can mark a cross-agent interface ACCEPTED.

## D-001 — No hosted agent execution
- Status: ACCEPTED
- Date: 2026-12-22
- Decision: No GitHub Actions or hosted workflow is used to launch agents. Execution is local and opt-in.
- Rationale: Preserve the project's no-Actions rule and local-first operating model.
- Affected agents: 01–10.
- Acceptance evidence: Repository contains no newly added workflow for agent dispatch.

## D-002 — Shared communication is Git-native
- Status: ACCEPTED
- Date: 2026-12-22
- Decision: Issues are task contracts; `AGENTS.md` is the common rulebook; STATUS, MESSAGES and DECISIONS are the shared coordination records; PRs are the review/handoff mechanism.
- Rationale: Agents can communicate asynchronously without direct agent-to-agent network access.
- Affected agents: 01–10.

## D-003 — Agent branches require controlled synchronization
- Status: ACCEPTED
- Date: 2026-12-22
- Decision: Agent branches must be checked against the current integration base before use. The coordinator alone proposes synchronization order; agents must not independently rebase, merge or force-push.
- Rationale: Existing task branches are behind the integration branch and must not silently work from stale code.
- Affected agents: 01–10.
