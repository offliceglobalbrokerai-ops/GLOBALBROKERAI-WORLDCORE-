# Agent 12 — Workspace & Collaboration

- Canonical issue: #46
- Branch: `agents/agent-12-workspace-collaboration-20261222`
- Status: NOT STARTED

## Mission
Workspaces, organizations, teams, membership, invitations, role assignment through server-side authorization, workspace switching and audit history. Coordinate with Agents 02/03/05. Do not duplicate authentication or infer permissions from client-supplied role/tenant IDs.

## Implementation checklist
1. Read `AGENTS.md`, the canonical GitHub Issue #46, `docs/agent-coordination/STATUS.md`, `MESSAGES.md`, and `DECISIONS.md`.
2. Inspect the current integration branch and existing implementation before changing code; avoid duplicate modules and preserve compatibility.
3. Record baseline, owned paths, upstream dependencies and proposed interfaces in coordination records before implementation.
4. Implement a small, working end-to-end slice in the assigned domain; use existing repository patterns and structured data.
5. Add focused regression tests and update documentation/API contracts/migrations as applicable.
6. Coordinate shared interfaces with the named agents; do not edit their owned files without recorded agreement.
7. Run focused tests and static checks locally. Record exact commands and unedited results; use NOT RUN if no runtime is available.
8. Commit only to this agent branch. Do not push, merge, rebase, force-push, edit workflows or modify main.

## Acceptance criteria
- Workspace, membership, invitation and role API/model.
- Tests for cross-tenant denial, unauthorized role changes and invitation lifecycle.
- Idempotent documented migrations.

## Mandatory constraints
- No GitHub Actions or workflow changes.
- Preserve local-first Free Core; no required paid AI, cloud, billing or remote license check.
- Server derives actor, tenant and permissions; deny by default.
- Treat imported data, provider output and plugin content as untrusted.
- No credentials, private keys, production data or secrets in commits.
- Never claim unrun tests or unimplemented behavior as complete.

## Handoff format
Report changed paths, commit SHA, API/schema changes, migrations, tests with exact outputs, security/privacy risks, known gaps, and explicit questions for dependent agents. Update the shared status and message board per `AGENTS.md`.
