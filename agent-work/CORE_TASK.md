# Agent 19 — Communications & Notifications

- Canonical issue: #53
- Branch: `agents/agent-19-communications-notifications-20261222`
- Status: NOT STARTED

## Mission
In-app notifications, user preferences, delivery history and consent-based email/calendar/messaging connector interfaces with fake providers for tests. Coordinate with Agents 02/05/06. Never read/send messages without consent or expose connector secrets.

## Implementation checklist
1. Read `AGENTS.md`, the canonical GitHub Issue #53, `docs/agent-coordination/STATUS.md`, `MESSAGES.md`, and `DECISIONS.md`.
2. Inspect the current integration branch and existing implementation before changing code; avoid duplicate modules and preserve compatibility.
3. Record baseline, owned paths, upstream dependencies and proposed interfaces in coordination records before implementation.
4. Implement a small, working end-to-end slice in the assigned domain; use existing repository patterns and structured data.
5. Add focused regression tests and update documentation/API contracts/migrations as applicable.
6. Coordinate shared interfaces with the named agents; do not edit their owned files without recorded agreement.
7. Run focused tests and static checks locally. Record exact commands and unedited results; use NOT RUN if no runtime is available.
8. Commit only to this agent branch. Do not push, merge, rebase, force-push, edit workflows or modify main.

## Acceptance criteria
- Tests for preferences, consent, revocation and fake-provider delivery.
- Secrets handled only through approved existing boundary.
- Documented connector scopes and contracts.

## Mandatory constraints
- No GitHub Actions or workflow changes.
- Preserve local-first Free Core; no required paid AI, cloud, billing or remote license check.
- Server derives actor, tenant and permissions; deny by default.
- Treat imported data, provider output and plugin content as untrusted.
- No credentials, private keys, production data or secrets in commits.
- Never claim unrun tests or unimplemented behavior as complete.

## Handoff format
Report changed paths, commit SHA, API/schema changes, migrations, tests with exact outputs, security/privacy risks, known gaps, and explicit questions for dependent agents. Update the shared status and message board per `AGENTS.md`.
