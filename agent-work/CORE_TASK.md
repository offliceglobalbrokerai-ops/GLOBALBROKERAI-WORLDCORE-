# Agent 15 — Frontend & Design System

- Canonical issue: #49
- Branch: `agents/agent-15-frontend-design-system-20261222`
- Status: NOT STARTED

## Mission
Responsive user interface shell, navigation, shared components/design tokens, accessible states, localization-ready UI and at least one real API-backed workflow. Coordinate with Agents 05/06/10/14. Do not ship static mock data as functioning features.

## Implementation checklist
1. Read `AGENTS.md`, the canonical GitHub Issue #49, `docs/agent-coordination/STATUS.md`, `MESSAGES.md`, and `DECISIONS.md`.
2. Inspect the current integration branch and existing implementation before changing code; avoid duplicate modules and preserve compatibility.
3. Record baseline, owned paths, upstream dependencies and proposed interfaces in coordination records before implementation.
4. Implement a small, working end-to-end slice in the assigned domain; use existing repository patterns and structured data.
5. Add focused regression tests and update documentation/API contracts/migrations as applicable.
6. Coordinate shared interfaces with the named agents; do not edit their owned files without recorded agreement.
7. Run focused tests and static checks locally. Record exact commands and unedited results; use NOT RUN if no runtime is available.
8. Commit only to this agent branch. Do not push, merge, rebase, force-push, edit workflows or modify main.

## Acceptance criteria
- Runnable UI shell, navigation and at least one API-backed workflow.
- Component/UI tests using the repository's existing stack.
- Run and accessibility documentation.

## Mandatory constraints
- No GitHub Actions or workflow changes.
- Preserve local-first Free Core; no required paid AI, cloud, billing or remote license check.
- Server derives actor, tenant and permissions; deny by default.
- Treat imported data, provider output and plugin content as untrusted.
- No credentials, private keys, production data or secrets in commits.
- Never claim unrun tests or unimplemented behavior as complete.

## Handoff format
Report changed paths, commit SHA, API/schema changes, migrations, tests with exact outputs, security/privacy risks, known gaps, and explicit questions for dependent agents. Update the shared status and message board per `AGENTS.md`.
