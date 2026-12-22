# Superseded — use the integration branch

This document was created on the wrong branch and is retained only to prevent conflicting instructions.

**Do not use this file as the execution plan.**

The authoritative core completion plan is:
- Branch: `integration/worldcore-unification-20261222`
- File: `docs/CORE_COMPLETION_COMMAND.md`
- Managed local runner: `worldcore-agent-fleet`
- Canonical managed issues: #13–#22
- Runner implementation: `worldcore/ai/agent_fleet.py`

The local runner uses Codex CLI, GitHub CLI and separate Git worktrees. It does not use GitHub Actions. Never write directly to `main`.

Agent task briefs are stored in `agent-work/CORE_TASK.md` on each corresponding `agents/agent-*` branch. A task brief or issue does not itself launch an agent process.
